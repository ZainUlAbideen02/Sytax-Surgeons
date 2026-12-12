from __future__ import annotations

import hashlib
import importlib.util
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

from app.config import Settings, get_settings
from app.schemas import PiperVoiceRead, PiperVoicesResponse

logger = logging.getLogger(__name__)
_ARABIC = re.compile(r"[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff]")
_LATIN = re.compile(r"[A-Za-z]")
_PASHTO = set("ټځڅډړږښګڼېۍۀ")
_SENTENCE_BREAK = re.compile(r"(?<=[.!?؟۔！？])\s+|\n+")
_CACHE_LOCK = threading.RLock()
_CACHE_TTL_SECONDS = 24 * 60 * 60
_CACHE_MAX_BYTES = 128 * 1024 * 1024


class PiperUnavailable(RuntimeError):
    """Piper or a configured model is not ready."""


class PiperInputError(ValueError):
    """The requested speech language, voice or text is not supported."""


def _voice_directory(settings: Settings) -> Path:
    return Path(settings.piper_voice_dir).expanduser().resolve()


def _voice_language(voice_id: str) -> str | None:
    if voice_id.startswith("ur_PK-"):
        return "ur"
    if voice_id.startswith("en_") or voice_id.startswith("en-"):
        return "en"
    return None


def _configured_voice_ids(settings: Settings) -> set[str]:
    return {
        settings.piper_urdu_voice.strip(),
        settings.piper_urdu_alternate_voice.strip(),
        settings.piper_english_voice.strip(),
    } - {""}


def _available_model_paths(settings: Settings) -> dict[str, Path]:
    voice_dir = _voice_directory(settings)
    if not voice_dir.is_dir():
        return {}
    voices: dict[str, Path] = {}
    for model in voice_dir.rglob("*.onnx"):
        voice_id = model.name.removesuffix(".onnx")
        language = _voice_language(voice_id)
        if language and Path(f"{model}.json").is_file():
            voices[voice_id] = model.resolve()
    return voices


def _piper_command(settings: Settings) -> list[str] | None:
    configured = settings.piper_executable_path.strip()
    if configured:
        executable = Path(configured).expanduser()
        if not executable.is_file() or not os.access(executable, os.X_OK):
            return None
        return [str(executable.resolve())]
    if importlib.util.find_spec("piper_tts") is None:
        return None
    return [sys.executable, "-m", "piper_tts"]


def _label_for_voice(voice_id: str) -> str:
    labels = {
        "ur_PK-fasih-medium": "Fasih · Urdu (Pakistan)",
        "ur_PK-aegis_female-medium": "Aegis Female · Urdu (Pakistan)",
        "en_US-lessac-medium": "Lessac · English (US)",
    }
    return labels.get(voice_id, voice_id.replace("_", " ").replace("-", " "))


def get_voice_status(settings: Settings | None = None) -> PiperVoicesResponse:
    cfg = settings or get_settings()
    models = _available_model_paths(cfg)
    command_ready = _piper_command(cfg) is not None
    configured = _configured_voice_ids(cfg)
    voice_rows = [
        PiperVoiceRead(
            id=voice_id,
            language=_voice_language(voice_id),
            label=_label_for_voice(voice_id),
            default=voice_id in (cfg.piper_urdu_voice, cfg.piper_english_voice),
        )
        for voice_id in sorted(models)
    ]
    defaults_ready = (
        cfg.piper_urdu_voice in models
        and cfg.piper_english_voice in models
        and command_ready
        and cfg.piper_enabled
    )
    error_message = None
    if not cfg.piper_enabled:
        error_message = "Piper TTS is disabled. Please contact the Dastak administrator."
    elif not command_ready:
        error_message = "Piper TTS is not installed or its executable is unavailable. Please contact the Dastak administrator."
    elif cfg.piper_urdu_voice not in models or cfg.piper_english_voice not in models:
        error_message = "A configured Piper voice model is unavailable. Please contact the Dastak administrator."
    return PiperVoicesResponse(
        enabled=cfg.piper_enabled,
        available=defaults_ready,
        default_language="en" if cfg.piper_default_language.lower() == "en" else "ur",
        voices=voice_rows,
        error_message=error_message,
    )


def _language_segments(text: str, requested_language: str, settings: Settings) -> list[tuple[str, str]]:
    if requested_language == "ps" or (requested_language == "auto" and any(c in _PASHTO for c in text)):
        raise PiperInputError("Piper has no configured Pashto model. This deployment supports Urdu and English speech.")
    if requested_language in {"ur", "en"}:
        return [(text, requested_language)]

    default_language = "en" if settings.piper_default_language.lower() == "en" else "ur"
    sentences = [part for part in _SENTENCE_BREAK.split(text.strip()) if part]
    output: list[tuple[str, str]] = []
    for sentence in sentences:
        active_language: str | None = None
        fragment: list[str] = []
        for char in sentence:
            if _ARABIC.fullmatch(char):
                char_language = "ur"
            elif _LATIN.fullmatch(char):
                char_language = "en"
            else:
                char_language = active_language or default_language
            if active_language and char_language != active_language:
                value = "".join(fragment)
                if value.strip():
                    output.append((value, active_language))
                fragment = []
            active_language = char_language
            fragment.append(char)
        if fragment and active_language:
            value = "".join(fragment)
            if value.strip():
                output.append((value, active_language))

    merged: list[tuple[str, str]] = []
    for value, language in output:
        if merged and merged[-1][1] == language:
            merged[-1] = (merged[-1][0] + value, language)
        else:
            merged.append((value, language))
    return merged or [(text, default_language)]


def _chunk_text(text: str, max_chars: int = 700) -> list[str]:
    sentences = [part.strip() for part in _SENTENCE_BREAK.split(text) if part.strip()]
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        words = sentence.split()
        if not words:
            continue
        if len(sentence) > max_chars:
            segments: list[str] = []
            fragment = ""
            for word in words:
                if fragment and len(fragment) + len(word) + 1 > max_chars:
                    segments.append(fragment)
                    fragment = word
                else:
                    fragment = f"{fragment} {word}".strip()
            if fragment:
                segments.append(fragment)
        else:
            segments = [sentence]
        for segment in segments:
            if current and len(current) + len(segment) + 1 > max_chars:
                chunks.append(current)
                current = segment
            else:
                current = f"{current} {segment}".strip()
    if current:
        chunks.append(current)
    return chunks


def _prune_cache(cache_dir: Path) -> None:
    now = time.time()
    entries: list[tuple[float, int, Path]] = []
    for path in cache_dir.glob("*.wav"):
        try:
            stat = path.stat()
        except OSError:
            continue
        if now - stat.st_mtime > _CACHE_TTL_SECONDS:
            path.unlink(missing_ok=True)
        else:
            entries.append((stat.st_mtime, stat.st_size, path))
    total = sum(size for _, size, _ in entries)
    for _modified, size, path in sorted(entries):
        if total <= _CACHE_MAX_BYTES:
            break
        path.unlink(missing_ok=True)
        total -= size


def _append_wave_frames(destination: wave.Wave_write, source_path: Path, expected_params: tuple | None) -> tuple:
    with wave.open(str(source_path), "rb") as source:
        params = source.getparams()
        current = (params.nchannels, params.sampwidth, params.framerate, params.comptype)
        if expected_params is not None and current != expected_params:
            raise PiperUnavailable("Configured Piper voices returned incompatible audio formats.")
        if expected_params is None:
            destination.setparams(params)
        destination.writeframes(source.readframes(source.getnframes()))
        return current


def _run_module_group(
    command: list[str],
    voice_id: str,
    chunks: list[str],
    work_dir: Path,
    settings: Settings,
) -> list[Path]:
    input_file = work_dir / f"{voice_id}-input.txt"
    output_dir = work_dir / f"{voice_id}-output"
    output_dir.mkdir()
    input_file.write_text("\n".join(chunks) + "\n", encoding="utf-8")
    args = command + [
        "-m", voice_id,
        "--data-dir", str(_voice_directory(settings)),
        "--input-file", str(input_file),
        "--output-dir", str(output_dir),
        "--output-dir-naming", "timestamp",
    ]
    try:
        subprocess.run(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=settings.piper_timeout_seconds,
            check=True,
            cwd=work_dir,
        )
    except subprocess.TimeoutExpired as exc:
        raise PiperUnavailable("Piper speech generation timed out. Please try shorter text.") from exc
    except subprocess.CalledProcessError as exc:
        raise PiperUnavailable("Piper could not generate speech with the configured voice.") from exc
    except OSError as exc:
        raise PiperUnavailable("Piper could not be started. Please contact the Dastak administrator.") from exc
    outputs = sorted(output_dir.glob("*.wav"), key=lambda path: (path.stat().st_mtime_ns, path.name))
    if len(outputs) != len(chunks):
        raise PiperUnavailable("Piper did not return speech audio for all text segments.")
    return outputs


def synthesize_speech(
    text: str,
    *,
    language: str = "auto",
    voice_id: str | None = None,
    settings: Settings | None = None,
) -> Path:
    cfg = settings or get_settings()
    clean_text = re.sub(r"\s+", " ", text).strip()
    if not clean_text:
        raise PiperInputError("Enter text to listen to.")
    if len(clean_text) > min(max(cfg.piper_max_chars, 200), 50000):
        raise PiperInputError(f"Text is too long to read aloud. Limit: {cfg.piper_max_chars} characters.")

    status = get_voice_status(cfg)
    if not status.available:
        raise PiperUnavailable(status.error_message or "Piper TTS is not configured.")
    models = _available_model_paths(cfg)
    segments = _language_segments(clean_text, language, cfg)
    if voice_id:
        if voice_id not in models:
            raise PiperInputError("The selected Piper voice is not installed.")
        selected_language = _voice_language(voice_id)
        if language == "ur" and selected_language != "ur":
            raise PiperInputError("Choose an Urdu voice for Urdu speech.")
        if language == "en" and selected_language != "en":
            raise PiperInputError("Choose an English voice for English speech.")
        segments = [(segment, selected_language or segment_language) for segment, segment_language in segments]

    chunk_voice_pairs: list[tuple[str, str]] = []
    for segment, segment_language in segments:
        if segment_language == "ur":
            selected = voice_id if voice_id and _voice_language(voice_id) == "ur" else cfg.piper_urdu_voice
        elif segment_language == "en":
            selected = voice_id if voice_id and _voice_language(voice_id) == "en" else cfg.piper_english_voice
        else:
            raise PiperInputError("Piper does not have a configured voice for this language.")
        if selected not in models:
            raise PiperUnavailable("A configured Piper voice model is unavailable. Please contact the Dastak administrator.")
        chunk_voice_pairs.extend((chunk, selected) for chunk in _chunk_text(segment))

    identity = json.dumps({"segments": chunk_voice_pairs, "engine": "piper-tts"}, ensure_ascii=False, sort_keys=True)
    cache_key = hashlib.sha256(identity.encode("utf-8")).hexdigest()
    cache_dir = Path(cfg.piper_cache_dir).expanduser().resolve()
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / f"{cache_key}.wav"

    with _CACHE_LOCK:
        _prune_cache(cache_dir)
        if cache_path.is_file() and cache_path.stat().st_size >= 44:
            os.utime(cache_path, None)
            return cache_path

    command = _piper_command(cfg)
    if command is None:
        raise PiperUnavailable("Piper TTS is not installed or its executable is unavailable. Please contact the Dastak administrator.")

    with tempfile.TemporaryDirectory(prefix="dastak-piper-") as temporary:
        work_dir = Path(temporary)
        by_voice: dict[str, list[tuple[int, str]]] = {}
        for index, (chunk, selected_voice) in enumerate(chunk_voice_pairs):
            by_voice.setdefault(selected_voice, []).append((index, chunk))
        ordered_paths: list[Path | None] = [None] * len(chunk_voice_pairs)
        for selected_voice, indexed_chunks in by_voice.items():
            generated = _run_module_group(
                command,
                selected_voice,
                [chunk for _index, chunk in indexed_chunks],
                work_dir,
                cfg,
            )
            for (index, _chunk), generated_path in zip(indexed_chunks, generated):
                ordered_paths[index] = generated_path
        audio_paths = [path for path in ordered_paths if path is not None]

        if not audio_paths:
            raise PiperUnavailable("Piper did not return a speech audio file.")
        temporary_output = work_dir / "combined.wav"
        with wave.open(str(temporary_output), "wb") as output:
            expected_params = None
            for audio_path in audio_paths:
                expected_params = _append_wave_frames(output, audio_path, expected_params)
        if temporary_output.stat().st_size < 44:
            raise PiperUnavailable("Piper returned an empty speech audio file.")
        temporary_cache = cache_dir / f"{cache_key}.tmp"
        try:
            shutil.copyfile(temporary_output, temporary_cache)
            os.replace(temporary_cache, cache_path)
        finally:
            temporary_cache.unlink(missing_ok=True)
    return cache_path
