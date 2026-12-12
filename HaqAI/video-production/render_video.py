from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
import textwrap
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont


ROOT = Path(__file__).resolve().parent
RAW = ROOT / "raw"
AUDIO = ROOT / "audio"
WORK = ROOT / "rendered"
PUBLIC = ROOT.parent / "frontend" / "public" / "videos"
NARRATION = ROOT / "narration-en.json"
GAP = 0.32
FPS = 30
SIZE = (1920, 1080)
FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"
FONT_REG = "C:/Windows/Fonts/arial.ttf"
FONT_BOLD = "C:/Windows/Fonts/arialbd.ttf"


def run(args: list[str]) -> None:
    subprocess.run(args, check=True, cwd=ROOT)


def get_wav_duration(file: Path) -> float:
    with wave.open(str(file), "rb") as source:
        return source.getnframes() / source.getframerate()


def ffprobe_duration(file: Path) -> float:
    result = subprocess.run(
        [FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(file)],
        check=True,
        capture_output=True,
        text=True,
    )
    return float(result.stdout.strip())


def srt_time(value: float) -> str:
    milliseconds = round(value * 1000)
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, millis = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02},{millis:03}"


def build_voice_and_subtitles(lines: list[dict]) -> tuple[list[float], float, Path]:
    files = [AUDIO / f"line-{index:02}.wav" for index in range(1, len(lines) + 1)]
    with wave.open(str(files[0]), "rb") as first:
        params = first.getparams()
        frame_width = params.nchannels * params.sampwidth
        rate = params.framerate
    durations = [get_wav_duration(file) for file in files]
    silence = b"\0" * round(rate * GAP) * frame_width
    joined = bytearray()
    subtitle_blocks: list[str] = []
    cursor = 0.0
    for index, (file, line, duration) in enumerate(zip(files, lines, durations), start=1):
        with wave.open(str(file), "rb") as segment:
            segment_params = segment.getparams()
            if segment_params[:3] != params[:3] or segment_params.comptype != params.comptype:
                raise RuntimeError(f"Narration WAV format differs: {file.name}")
            joined.extend(segment.readframes(segment.getnframes()))
        start = cursor + 0.10
        end = cursor + max(0.4, duration - 0.12)
        caption = "\n".join(textwrap.wrap(line["text"], width=48))
        subtitle_blocks.append(f"{index}\n{srt_time(start)} --> {srt_time(end)}\n{caption}")
        cursor += duration
        if index < len(files):
            joined.extend(silence)
            cursor += GAP

    source_voice = AUDIO / "dastak-intro-voiceover.wav"
    with wave.open(str(source_voice), "wb") as output:
        output.setparams(params)
        output.writeframes(joined)
    public_voice = PUBLIC / "dastak-intro-voiceover.wav"
    shutil.copy2(source_voice, public_voice)

    source_srt = AUDIO / "dastak-intro-en.srt"
    source_srt.write_text("\n\n".join(subtitle_blocks) + "\n", encoding="utf-8-sig")
    public_srt = PUBLIC / "dastak-intro-en.srt"
    shutil.copy2(source_srt, public_srt)
    srt_text = source_srt.read_text(encoding="utf-8-sig")
    vtt_text = "WEBVTT\n\n" + re.sub(r"(\d{2}:\d{2}:\d{2}),(\d{3})", r"\1.\2", srt_text)
    source_vtt = AUDIO / "dastak-intro-en.vtt"
    source_vtt.write_text(vtt_text, encoding="utf-8")
    shutil.copy2(source_vtt, PUBLIC / "dastak-intro-en.vtt")
    return durations, cursor, source_voice


def build_ambient_music(duration: float) -> Path:
    rate = 48_000
    total_frames = math.ceil(duration * rate)
    music = np.zeros(total_frames, dtype=np.float64)
    chords = [
        (130.81, 164.81, 196.00, 261.63),  # C major
        (174.61, 220.00, 261.63, 349.23),  # F major
        (110.00, 130.81, 164.81, 220.00),  # A minor
        (98.00, 123.47, 146.83, 196.00),   # G major
    ]
    step = 4.0
    block = 4.8
    fade = 0.65
    weights = (0.52, 0.30, 0.20, 0.10)
    for block_index, start in enumerate(np.arange(0, duration, step)):
        end = min(duration, start + block)
        first = round(start * rate)
        last = min(total_frames, round(end * rate))
        sample_t = np.arange(last - first, dtype=np.float64) / rate
        local_duration = (last - first) / rate
        envelope = np.minimum(1.0, sample_t / fade)
        envelope *= np.minimum(1.0, (local_duration - sample_t) / fade)
        chord = chords[block_index % len(chords)]
        pad = np.zeros_like(sample_t)
        for frequency, weight in zip(chord, weights):
            pad += weight * np.sin(2 * np.pi * frequency * sample_t)
            pad += 0.22 * weight * np.sin(2 * np.pi * frequency * 2.0 * sample_t)
        music[first:last] += pad * envelope
    peak = max(1.0, float(np.max(np.abs(music))) / 0.16)
    music = np.clip(music / peak, -1.0, 1.0)
    stereo = np.column_stack((music, music * 0.96))
    samples = (stereo * 32767).astype("<i2")
    output_path = AUDIO / "dastak-intro-ambient-music.wav"
    with wave.open(str(output_path), "wb") as output:
        output.setnchannels(2)
        output.setsampwidth(2)
        output.setframerate(rate)
        output.writeframes(samples.tobytes())
    return output_path


def gradient_card(path: Path, kind: str) -> None:
    width, height = SIZE
    left = np.array((10, 32, 51), dtype=np.float64)
    right = np.array((15, 58, 76), dtype=np.float64)
    gradient = np.zeros((height, width, 3), dtype=np.uint8)
    for x in range(width):
        ratio = x / (width - 1)
        color = left * (1 - ratio) + right * ratio
        gradient[:, x, :] = color.astype(np.uint8)
    image = Image.fromarray(gradient, "RGB").convert("RGBA")
    glow = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    glow_draw.ellipse((1200, 110, 2020, 930), fill=(15, 118, 110, 60))
    glow = glow.filter(ImageFilter.GaussianBlur(120))
    image.alpha_composite(glow)
    draw = ImageDraw.Draw(image)
    for inset, alpha in ((0, 48), (95, 32), (190, 21)):
        draw.ellipse((1240 + inset, 150 + inset, 1860 - inset, 770 - inset), outline=(138, 226, 215, alpha), width=3)
    for row in range(8):
        for column in range(10):
            x = 1460 + column * 30
            y = 820 + row * 28
            draw.ellipse((x, y, x + 4, y + 4), fill=(140, 221, 211, 55))

    regular = ImageFont.truetype(FONT_REG, 28)
    small = ImageFont.truetype(FONT_BOLD, 24)
    headline = ImageFont.truetype(FONT_BOLD, 71)
    subhead = ImageFont.truetype(FONT_REG, 34)
    accent = (140, 226, 215, 255)
    paper = (248, 246, 241, 255)
    muted = (205, 222, 225, 255)

    draw.rounded_rectangle((150, 164, 166, 256), radius=8, fill=(15, 118, 110, 255))
    draw.text((205, 177), "DASTAK · CITIZEN ASSISTANCE", font=small, fill=accent)
    if kind == "intro":
        draw.text((205, 350), "Government opportunities exist.", font=headline, fill=paper)
        draw.text((205, 457), "Finding what applies can be hard.", font=headline, fill=accent)
        draw.multiline_text(
            (208, 610),
            "Notices, deadlines, and eligibility can be\ndifficult to make sense of.",
            font=subhead,
            fill=muted,
            spacing=16,
        )
        draw.text((208, 830), "FOR PEOPLE ACROSS PAKISTAN", font=regular, fill=accent)
    else:
        logo = ImageFont.truetype(FONT_BOLD, 90)
        draw.text((205, 330), "DASTAK", font=logo, fill=paper)
        draw.multiline_text(
            (208, 474),
            "Your opportunities deserve\nto be discovered.",
            font=headline,
            fill=accent,
            spacing=16,
        )
        draw.rounded_rectangle((205, 725, 735, 818), radius=44, fill=(15, 118, 110, 255))
        draw.text((250, 749), "Explore Dastak today", font=ImageFont.truetype(FONT_BOLD, 34), fill=paper)
        draw.text((208, 866), "Independent guidance · Confirm details with the department", font=regular, fill=muted)
    image.convert("RGB").save(path, quality=96)


def make_card(image: Path, output: Path, duration: float) -> None:
    frames = round(duration * FPS)
    fade_out = max(0.4, duration - 0.55)
    vf = (
        f"zoompan=z='min(1.035,1+0.000105*on)':"
        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1920x1080:fps={FPS},"
        f"fade=t=in:st=0:d=0.7,fade=t=out:st={fade_out:.3f}:d=0.55,"
        "format=yuv420p,setsar=1"
    )
    run([
        FFMPEG, "-y", "-v", "error", "-loop", "1", "-framerate", str(FPS), "-i", str(image),
        "-vf", vf, "-frames:v", str(frames), "-an", "-c:v", "libx264", "-preset", "fast",
        "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS), str(output),
    ])


def render_raw_slice(
    source: Path,
    output: Path,
    *,
    start: float,
    duration: float,
    speed: float = 1.0,
    crop: tuple[int, int, int, int] | None = None,
    label: str | None = None,
) -> None:
    filters: list[str] = []
    if crop:
        crop_w, crop_h, crop_x, crop_y = crop
        filters.append(f"crop={crop_w}:{crop_h}:{crop_x}:{crop_y}")
    filters.extend(["scale=1920:1080:force_original_aspect_ratio=increase", "crop=1920:1080", "setsar=1"])
    if speed != 1.0:
        filters.append(f"setpts=PTS/{speed:.5f}")
    filters.extend([f"fps={FPS}", "tpad=stop_mode=clone:stop_duration=24", f"trim=duration={duration:.3f}", "setpts=PTS-STARTPTS"])
    fade_out = max(0.25, duration - 0.35)
    filters.extend(["fade=t=in:st=0:d=0.22", f"fade=t=out:st={fade_out:.3f}:d=0.32", "format=yuv420p"])
    if label:
        safe_label = label.replace("'", "")
        ffmpeg_font = FONT_BOLD.replace("\\", "/").replace(":", r"\:")
        filters.append(
            f"drawtext=fontfile='{ffmpeg_font}':text='{safe_label}':fontcolor=white:fontsize=25:"
            "x=54:y=52:box=1:boxcolor=0x102A43@0.90:boxborderw=14"
        )
    run([
        FFMPEG, "-y", "-v", "error", "-ss", f"{start:.3f}", "-i", str(source),
        "-an", "-vf", ",".join(filters), "-t", f"{duration:.3f}", "-c:v", "libx264",
        "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS), str(output),
    ])


def join_ask_slices(parts: list[Path], output: Path, target_duration: float) -> None:
    durations = [ffprobe_duration(part) for part in parts]
    args: list[str] = [FFMPEG, "-y", "-v", "error"]
    for part in parts:
        args.extend(["-i", str(part)])
    filters = []
    current = "0:v"
    elapsed = durations[0]
    transition = 0.16
    for index in range(1, len(parts)):
        next_label = f"v{index}"
        offset = elapsed - transition * index
        filters.append(
            f"[{current}][{index}:v]xfade=transition=fade:duration={transition:.3f}:offset={offset:.3f}[{next_label}]"
        )
        current = next_label
        elapsed += durations[index]
    filters.append(f"[{current}]tpad=stop_mode=clone:stop_duration=24,trim=duration={target_duration:.3f},setpts=PTS-STARTPTS,format=yuv420p[vout]")
    args.extend([
        "-filter_complex", ";".join(filters), "-map", "[vout]", "-an", "-t", f"{target_duration:.3f}",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS), str(output),
    ])
    run(args)


def compose_master(clips: list[Path], durations: list[float], target_duration: float, output: Path) -> None:
    transition = 0.38
    args: list[str] = [FFMPEG, "-y", "-v", "error"]
    for clip in clips:
        args.extend(["-i", str(clip)])
    filters = []
    current = "0:v"
    elapsed = durations[0]
    for index in range(1, len(clips)):
        next_label = f"m{index}"
        offset = elapsed - transition * index
        filters.append(
            f"[{current}][{index}:v]xfade=transition=fade:duration={transition:.3f}:offset={offset:.3f}[{next_label}]"
        )
        current = next_label
        elapsed += durations[index]
    filters.append(f"[{current}]tpad=stop_mode=clone:stop_duration=12,trim=duration={target_duration:.3f},setpts=PTS-STARTPTS,format=yuv420p[vout]")
    args.extend([
        "-filter_complex", ";".join(filters), "-map", "[vout]", "-an", "-t", f"{target_duration:.3f}",
        "-c:v", "libx264", "-preset", "fast", "-crf", "19", "-pix_fmt", "yuv420p", "-r", str(FPS), str(output),
    ])
    run(args)


def main() -> None:
    PUBLIC.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    AUDIO.mkdir(parents=True, exist_ok=True)
    raw_names = [
        "01-home.webm",
        "02-ask-flow.webm",
        "03-source-search.webm",
        "04-discover-detail.webm",
        "04-discover-detail-portal.webm",
        "05-dashboard.webm",
    ]
    for name in raw_names:
        if not (RAW / name).exists():
            raise FileNotFoundError(RAW / name)

    narration = json.loads(NARRATION.read_text(encoding="utf-8"))
    durations, voice_duration, voice_file = build_voice_and_subtitles(narration)
    groups = {
        "problem": [0, 1],
        "home": [2],
        "ask": [3, 4, 5],
        "research": [6, 7],
        "discover": [8],
        "detail": [9, 10],
        "dashboard": [11],
        "closing": [12],
    }
    scene_duration = {
        key: sum(durations[index] for index in indexes)
        + GAP * (len(indexes) if key != "closing" else len(indexes) - 1)
        for key, indexes in groups.items()
    }
    if abs(sum(scene_duration.values()) - voice_duration) > 0.03:
        raise RuntimeError("Scene timing does not align with voiceover timing.")

    intro_png = WORK / "intro-card.png"
    outro_png = WORK / "outro-card.png"
    gradient_card(intro_png, "intro")
    gradient_card(outro_png, "outro")
    intro = WORK / "intro-card.mp4"
    outro = WORK / "outro-card.mp4"
    make_card(intro_png, intro, scene_duration["problem"])
    make_card(outro_png, outro, scene_duration["closing"])

    home = WORK / "home.mp4"
    render_raw_slice(RAW / "01-home.webm", home, start=0, duration=scene_duration["home"], label="DASTAK | LIVE WEBSITE")

    ask_parts: list[Path] = []
    ask_slice_specs = [(0.5, 2.5), (14.6, 3.7), (20.0, 6.0), (28.0, 5.1)]
    for index, (start, duration) in enumerate(ask_slice_specs, start=1):
        part = WORK / f"ask-part-{index}.mp4"
        render_raw_slice(
            RAW / "02-ask-flow.webm",
            part,
            start=start,
            duration=duration,
            label="FICTIONAL DEMO NOTICE | OCR FALLBACK",
        )
        ask_parts.append(part)
    ask = WORK / "ask-flow.mp4"
    join_ask_slices(ask_parts, ask, scene_duration["ask"])

    research = WORK / "source-search.mp4"
    render_raw_slice(
        RAW / "03-source-search.webm",
        research,
        start=0,
        duration=scene_duration["research"],
        label="LIVE SEARCH · UNVERIFIED CANDIDATES",
    )

    discover = WORK / "discover.mp4"
    render_raw_slice(
        RAW / "04-discover-detail.webm",
        discover,
        start=0,
        duration=scene_duration["discover"],
        label="DISCOVER | SEARCH AND FILTER",
    )

    detail = WORK / "scheme-detail.mp4"
    detail_duration = durations[9] + GAP
    render_raw_slice(
        RAW / "04-discover-detail.webm",
        detail,
        start=17.0,
        duration=detail_duration,
        label="KPEF SCHOLARSHIP | ELIGIBILITY AND APPLICATION",
    )

    portal = WORK / "official-portal.mp4"
    portal_duration = durations[10] + GAP
    render_raw_slice(
        RAW / "04-discover-detail-portal.webm",
        portal,
        start=0,
        duration=portal_duration,
        label="OFFICIAL KPEF APPLICATION PORTAL",
    )

    dashboard = WORK / "dashboard.mp4"
    render_raw_slice(
        RAW / "05-dashboard.webm",
        dashboard,
        start=4.75,
        duration=scene_duration["dashboard"],
        crop=(960, 540, 88, 320),
        label="SAVED OPPORTUNITY | DASHBOARD",
    )

    clips = [intro, home, ask, research, discover, detail, portal, dashboard, outro]
    clip_durations = [
        scene_duration["problem"], scene_duration["home"], scene_duration["ask"],
        scene_duration["research"], scene_duration["discover"], durations[9] + GAP,
        durations[10] + GAP, scene_duration["dashboard"], scene_duration["closing"],
    ]
    master = WORK / "silent-master.mp4"
    compose_master(clips, clip_durations, voice_duration, master)

    music_file = build_ambient_music(voice_duration)
    final_mp4 = PUBLIC / "dastak-intro.mp4"
    subtitle = PUBLIC / "dastak-intro-en.srt"
    run([
        FFMPEG, "-y", "-v", "error", "-i", str(master), "-i", str(voice_file), "-i", str(music_file), "-i", str(subtitle),
        "-filter_complex",
        "[1:a]aformat=channel_layouts=stereo,loudnorm=I=-17:TP=-1.5:LRA=10[voice];"
        "[2:a]volume=0.055,afade=t=in:st=0:d=2.5,afade=t=out:st=" + f"{max(0, voice_duration - 3):.3f}:d=2.5[music];"
        "[voice][music]amix=inputs=2:duration=longest:dropout_transition=1[aout]",
        "-map", "0:v:0", "-map", "[aout]", "-map", "3:s:0", "-t", f"{voice_duration:.3f}",
        "-c:v", "libx264", "-preset", "slow", "-crf", "21", "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-c:s", "mov_text", "-metadata:s:s:0", "language=eng",
        "-metadata:s:s:0", "title=English captions", "-movflags", "+faststart", str(final_mp4),
    ])

    poster_time = min(voice_duration - 2.0, scene_duration["problem"] + scene_duration["home"] + scene_duration["ask"] + scene_duration["research"] + scene_duration["discover"] + 2.4)
    poster = PUBLIC / "dastak-intro-poster.jpg"
    run([
        FFMPEG, "-y", "-v", "error", "-ss", f"{poster_time:.3f}", "-i", str(final_mp4),
        "-frames:v", "1", "-vf", "scale=1280:720", "-q:v", "2", str(poster),
    ])

    report = {
        "mp4": str(final_mp4),
        "poster": str(poster),
        "subtitles": str(subtitle),
        "captions_vtt": str(PUBLIC / "dastak-intro-en.vtt"),
        "voiceover": str(PUBLIC / "dastak-intro-voiceover.wav"),
        "duration_seconds": round(ffprobe_duration(final_mp4), 2),
        "resolution": "1920x1080",
        "fps": FPS,
        "video_codec": "H.264",
        "audio_codec": "AAC",
        "subtitle_track": "mov_text English",
        "voice": "Microsoft Mark local English TTS",
        "music": "Locally synthesized soft ambient pad",
    }
    (ROOT / "render-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
