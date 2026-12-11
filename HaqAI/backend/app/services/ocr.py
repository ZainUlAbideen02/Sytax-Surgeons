from dataclasses import dataclass, field
import io
import logging
import os
import re
import shutil
import threading
from typing import Any

import cv2
import fitz
import numpy as np
from PIL import Image
import pytesseract

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

_PADDLE_LOCK = threading.Lock()
_PADDLE_INSTANCES: dict[str, Any] = {}

_PASHTO_CHARS = set("ټځڅډړږښګڼېۍۀ")
_URDU_CHARS = set("ٹڈڑںےھہپچژگ")


class OCRProcessingError(RuntimeError):
    """Raised when document extraction cannot be performed safely."""


@dataclass
class OCRResult:
    text: str
    detected_language: str | None
    ocr_engine: str
    confidence: float | None
    low_confidence: bool
    page_count: int
    metadata: dict[str, Any] = field(default_factory=dict)


def detect_text_language(text: str) -> str | None:
    if not text or not text.strip():
        return None
    arabic_script = len(re.findall(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]", text))
    latin_script = len(re.findall(r"[A-Za-z]", text))
    total = arabic_script + latin_script
    if total == 0:
        return None

    if arabic_script > 0 and latin_script > 0 and min(arabic_script, latin_script) / total >= 0.25:
        return "mixed"

    if arabic_script >= latin_script:
        if any(ch in _PASHTO_CHARS for ch in text):
            return "ps"
        if any(ch in _URDU_CHARS for ch in text) or arabic_script > 0:
            return "ur"
    return "en"


def preprocess_image_for_ocr(image_bytes: bytes) -> tuple[np.ndarray, np.ndarray]:
    """
    Decode image bytes and apply OpenCV preprocessing (upscaling small screenshots,
    grayscale conversion, denoising, and adaptive contrast enhancement).
    Returns (preprocessed_bgr, original_bgr).
    """
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if bgr is None:
        with Image.open(io.BytesIO(image_bytes)) as pil_img:
            rgb = pil_img.convert("RGB")
            bgr = cv2.cvtColor(np.array(rgb), cv2.COLOR_RGB2BGR)

    h, w = bgr.shape[:2]
    if w < 1000:
        scale = min(2.0, 1200.0 / max(w, 1))
        bgr = cv2.resize(bgr, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC)

    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    denoised = cv2.bilateralFilter(gray, d=5, sigmaColor=50, sigmaSpace=50)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(denoised)
    preprocessed_bgr = cv2.cvtColor(enhanced, cv2.COLOR_GRAY2BGR)
    return preprocessed_bgr, bgr


def _resolve_tesseract_cmd(settings: Settings) -> str | None:
    if settings.tesseract_cmd.strip() and os.path.exists(settings.tesseract_cmd.strip()):
        return settings.tesseract_cmd.strip()
    which_cmd = shutil.which("tesseract")
    if which_cmd:
        return which_cmd
    win_default = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    if os.path.exists(win_default):
        return win_default
    return None


def _get_paddle_ocr(lang: str) -> Any | None:
    try:
        from paddleocr import PaddleOCR  # type: ignore import-not-found
    except ImportError:
        return None

    with _PADDLE_LOCK:
        if lang in _PADDLE_INSTANCES:
            return _PADDLE_INSTANCES[lang]
        try:
            instance = PaddleOCR(use_angle_cls=True, lang=lang, show_log=False)
        except TypeError:
            instance = PaddleOCR(use_angle_cls=True, lang=lang)
        except Exception as exc:  # noqa: BLE001
            logger.warning("PaddleOCR initialization failed (%s): %s", lang, type(exc).__name__)
            return None
        _PADDLE_INSTANCES[lang] = instance
        return instance


def _parse_paddle_output(raw_output: Any) -> tuple[str, float | None]:
    lines: list[str] = []
    scores: list[float] = []

    if not raw_output:
        return "", None

    # Handle PaddleOCR v2 nested list format: [ [ [box, (text, conf)], ... ] ]
    if isinstance(raw_output, list):
        for item in raw_output:
            if isinstance(item, dict):
                rec_texts = item.get("rec_texts") or []
                rec_scores = item.get("rec_scores") or []
                for idx, txt in enumerate(rec_texts):
                    if txt and str(txt).strip():
                        lines.append(str(txt).strip())
                        if idx < len(rec_scores):
                            scores.append(float(rec_scores[idx]))
            elif isinstance(item, list):
                for entry in item:
                    if isinstance(entry, (list, tuple)) and len(entry) >= 2:
                        rec = entry[1]
                        if isinstance(rec, (list, tuple)) and len(rec) >= 2:
                            txt = str(rec[0]).strip()
                            if txt:
                                lines.append(txt)
                                scores.append(float(rec[1]))

    text = "\n".join(lines).strip()
    conf = round(sum(scores) / len(scores), 4) if scores else None
    return text, conf


def _run_paddleocr_on_image(
    preprocessed_bgr: np.ndarray,
    original_bgr: np.ndarray,
    language_hint: str | None = None,
) -> tuple[str, float | None, str | None]:
    paddle_lang = "arabic" if language_hint in ("ur", "ps", "ar") else "en"
    ocr = _get_paddle_ocr(paddle_lang)
    if ocr is None and paddle_lang != "en":
        ocr = _get_paddle_ocr("en")
    if ocr is None:
        return "", None, "PaddleOCR package or model unavailable"

    best_text = ""
    best_conf: float | None = None

    for img in (original_bgr, preprocessed_bgr):
        try:
            if hasattr(ocr, "predict") and not hasattr(ocr, "ocr"):
                raw = ocr.predict(img)
            else:
                try:
                    raw = ocr.ocr(img, cls=True)
                except TypeError:
                    raw = ocr.ocr(img)
            txt, conf = _parse_paddle_output(raw)
            if txt and (len(txt) > len(best_text) or (best_conf or 0.0) < (conf or 0.0)):
                best_text = txt
                best_conf = conf
        except Exception as exc:  # noqa: BLE001
            logger.warning("PaddleOCR inference failed: %s", type(exc).__name__)
            return "", None, f"PaddleOCR execution failed ({type(exc).__name__})"

    return best_text, best_conf, None


def _run_tesseract_on_image(
    preprocessed_bgr: np.ndarray,
    original_bgr: np.ndarray,
    settings: Settings,
    language_hint: str | None = None,
) -> tuple[str, float | None, list[str]]:
    warnings: list[str] = []
    cmd = _resolve_tesseract_cmd(settings)
    if not cmd:
        raise OCRProcessingError("Neither PaddleOCR nor Tesseract binary is available on this host.")
    pytesseract.pytesseract.tesseract_cmd = cmd

    try:
        installed_langs = set(pytesseract.get_languages(config=""))
    except Exception:  # noqa: BLE001
        installed_langs = {"eng"}

    selected_langs: list[str] = []
    if language_hint in ("ur", "ps"):
        if language_hint == "ps" and "pus" in installed_langs:
            selected_langs.append("pus")
        if "urd" in installed_langs:
            selected_langs.append("urd")
        if not selected_langs and "ara" in installed_langs:
            selected_langs.append("ara")
        if not selected_langs:
            warnings.append(
                "Urdu/Pashto Tesseract language data is not installed on this server; "
                "recognition fell back to English. Please review and edit the extracted text carefully."
            )
    if "eng" in installed_langs or not selected_langs:
        selected_langs.append("eng")

    lang_arg = "+".join(dict.fromkeys(selected_langs))

    best_text = ""
    best_conf: float | None = None

    for img in (preprocessed_bgr, original_bgr):
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        pil_img = Image.fromarray(gray)
        data = pytesseract.image_to_data(
            pil_img,
            lang=lang_arg,
            config="--psm 6",
            output_type=pytesseract.Output.DICT,
        )
        words: list[str] = []
        confs: list[float] = []
        for idx, raw_word in enumerate(data.get("text", [])):
            word = (raw_word or "").strip()
            if not word:
                continue
            words.append(word)
            try:
                conf_val = float(data["conf"][idx])
                if conf_val >= 0:
                    confs.append(conf_val / 100.0)
            except (ValueError, TypeError, IndexError):
                pass

        # Preserve line breaks from image_to_string when words exist
        if words:
            text = pytesseract.image_to_string(pil_img, lang=lang_arg, config="--psm 6").strip()
            conf = round(sum(confs) / len(confs), 4) if confs else None
            if len(text) > len(best_text):
                best_text = text
                best_conf = conf

    return best_text, best_conf, warnings


def _extract_image_text(
    image_bytes: bytes,
    settings: Settings,
    language_hint: str | None = None,
) -> tuple[str, str, float | None, list[str]]:
    preprocessed_bgr, original_bgr = preprocess_image_for_ocr(image_bytes)
    warnings: list[str] = []

    if settings.ocr_primary_engine.lower() == "paddleocr":
        paddle_text, paddle_conf, paddle_warn = _run_paddleocr_on_image(
            preprocessed_bgr, original_bgr, language_hint=language_hint
        )
        if paddle_text and (paddle_conf is None or paddle_conf >= 0.45):
            return paddle_text, "paddleocr", paddle_conf, warnings
        if paddle_warn:
            warnings.append(f"Primary OCR ({paddle_warn}); used Tesseract fallback.")
        elif not paddle_text:
            warnings.append("Primary OCR returned no readable text; used Tesseract fallback.")

    tess_text, tess_conf, tess_warnings = _run_tesseract_on_image(
        preprocessed_bgr, original_bgr, settings, language_hint=language_hint
    )
    warnings.extend(tess_warnings)
    return tess_text, "tesseract", tess_conf, warnings


def extract_document_text(
    *,
    data: bytes,
    mime_type: str,
    language_hint: str | None = None,
    settings: Settings | None = None,
) -> OCRResult:
    cfg = settings or get_settings()
    warnings: list[str] = []

    if mime_type == "application/pdf":
        with fitz.open(stream=data, filetype="pdf") as pdf_doc:
            page_count = pdf_doc.page_count
            if page_count > cfg.max_pdf_pages:
                raise OCRProcessingError(
                    f"PDF has {page_count} pages, exceeding the limit of {cfg.max_pdf_pages}."
                )

            page_texts: list[str] = []
            page_engines: list[str] = []
            confidences: list[float] = []
            scanned_pages: list[int] = []
            embedded_pages: list[int] = []

            for page_idx in range(page_count):
                page = pdf_doc.load_page(page_idx)
                embedded = (page.get_text("text") or "").strip()
                non_ws_len = len(re.sub(r"\s+", "", embedded))
                if non_ws_len >= 30:
                    page_texts.append(embedded)
                    page_engines.append("pymupdf")
                    confidences.append(0.98)
                    embedded_pages.append(page_idx + 1)
                else:
                    pix = page.get_pixmap(dpi=220, alpha=False)
                    img_bytes = pix.tobytes("png")
                    ocr_txt, eng, conf, page_warnings = _extract_image_text(
                        img_bytes, cfg, language_hint=language_hint
                    )
                    if ocr_txt:
                        page_texts.append(ocr_txt)
                    page_engines.append(eng)
                    if conf is not None:
                        confidences.append(conf)
                    scanned_pages.append(page_idx + 1)
                    warnings.extend(page_warnings)

            combined_text = "\n\n".join(t for t in page_texts if t).strip()
            unique_engines = list(dict.fromkeys(page_engines))
            engine_label = "+".join(unique_engines) if unique_engines else "pymupdf"
            avg_conf = round(sum(confidences) / len(confidences), 4) if confidences else None
            detected_lang = detect_text_language(combined_text)
            low_conf = (
                not combined_text
                or avg_conf is None
                or avg_conf < cfg.ocr_low_confidence_threshold
            )
            if low_conf and combined_text:
                warnings.append(
                    "Extracted text has low OCR confidence and may contain errors. Please review and edit before submitting."
                )
            elif not combined_text:
                warnings.append(
                    "No readable text could be extracted from this PDF. Please verify the scan quality or enter the text manually."
                )

            return OCRResult(
                text=combined_text,
                detected_language=detected_lang,
                ocr_engine=engine_label,
                confidence=avg_conf,
                low_confidence=low_conf,
                page_count=page_count,
                metadata={
                    "page_count": page_count,
                    "embedded_text_pages": embedded_pages,
                    "scanned_ocr_pages": scanned_pages,
                    "warnings": list(dict.fromkeys(warnings)),
                    "low_confidence": low_conf,
                },
            )

    # Image document
    extracted_text, engine, conf, img_warnings = _extract_image_text(
        data, cfg, language_hint=language_hint
    )
    warnings.extend(img_warnings)
    detected_lang = detect_text_language(extracted_text)
    low_conf = (
        not extracted_text
        or conf is None
        or conf < cfg.ocr_low_confidence_threshold
    )
    if low_conf and extracted_text:
        warnings.append(
            "OCR confidence is low; extracted text may contain recognition errors, especially for Urdu or Pashto scripts. Please review and edit carefully."
        )
    elif not extracted_text:
        warnings.append(
            "No readable text was detected in this image. Try a clearer image or enter the text manually."
        )

    return OCRResult(
        text=extracted_text,
        detected_language=detected_lang,
        ocr_engine=engine,
        confidence=conf,
        low_confidence=low_conf,
        page_count=1,
        metadata={
            "page_count": 1,
            "warnings": list(dict.fromkeys(warnings)),
            "low_confidence": low_conf,
        },
    )
