from __future__ import annotations

from pathlib import Path
from html import escape
import json
import math
import argparse

try:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.util import Inches, Pt
except ModuleNotFoundError:
    Presentation = RGBColor = MSO_SHAPE = MSO_ANCHOR = PP_ALIGN = Inches = Pt = None
try:
    from reportlab.lib.colors import HexColor
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfgen import canvas
    from reportlab.platypus import Paragraph
except ModuleNotFoundError:
    HexColor = ParagraphStyle = canvas = Paragraph = None
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
ASSETS = Path(__file__).resolve().parent
PPTX_OUT = ROOT / "Dastak_Venturethon_2026_Presentation.pptx"
PDF_OUT = ROOT / "Dastak_Venturethon_2026_Presentation.pdf"
NOTES_OUT = ROOT / "Dastak_Venturethon_Speaker_Notes.md"
W, H = 1920, 1080
SLIDE_W_IN, SLIDE_H_IN = 13.333333, 7.5

COLORS = {
    "paper": "F8FAF6",
    "white": "FFFFFF",
    "ink": "122C3D",
    "dark": "0B4338",
    "green": "158474",
    "green2": "27A184",
    "mint": "E6F3ED",
    "mint2": "F0F7F3",
    "line": "D6E6DE",
    "muted": "526873",
    "muted2": "71838A",
    "gold": "F0B35B",
    "gold_bg": "FFF5E3",
    "blue": "DCEAF2",
    "red": "C65A48",
    "red_bg": "FBEDE9",
}


def rgb(key: str) -> RGBColor:
    h = COLORS.get(key, key).lstrip("#")
    return RGBColor.from_string(h)


def hx(key: str) -> str:
    return "#" + COLORS.get(key, key).lstrip("#")


def inch(px: float) -> float:
    return px / 144.0


def top_px(px: float, height: float = 0) -> float:
    return H - px - height


def add_bg(slide, color="paper"):
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(SLIDE_W_IN), Inches(SLIDE_H_IN))
    shape.fill.solid()
    shape.fill.fore_color.rgb = rgb(color)
    shape.line.fill.background()
    slide.shapes._spTree.remove(shape._element)
    slide.shapes._spTree.insert(2, shape._element)


def rect(slide, x, y, w, h, fill="white", line=None, radius=True, transparency=0):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    sh = slide.shapes.add_shape(kind, Inches(inch(x)), Inches(inch(y)), Inches(inch(w)), Inches(inch(h)))
    if fill is None:
        sh.fill.background()
    else:
        sh.fill.solid()
        sh.fill.fore_color.rgb = rgb(fill)
        if transparency:
            sh.fill.transparency = transparency
    if line:
        sh.line.color.rgb = rgb(line)
        sh.line.width = Pt(1)
    else:
        sh.line.fill.background()
    return sh


def oval(slide, x, y, w, h, fill="green", line=None):
    sh = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(inch(x)), Inches(inch(y)), Inches(inch(w)), Inches(inch(h)))
    sh.fill.solid()
    sh.fill.fore_color.rgb = rgb(fill)
    if line:
        sh.line.color.rgb = rgb(line)
        sh.line.width = Pt(1)
    else:
        sh.line.fill.background()
    return sh


def add_text(slide, value, x, y, w, h, size=36, color="ink", bold=False,
             align="left", valign="top", font="Arial", italic=False, margin=0,
             break_line=False, char_spacing=None):
    sh = slide.shapes.add_textbox(Inches(inch(x)), Inches(inch(y)), Inches(inch(w)), Inches(inch(h)))
    tf = sh.text_frame
    tf.clear()
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(inch(margin))
    tf.margin_top = tf.margin_bottom = Inches(inch(margin))
    tf.vertical_anchor = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}[valign]
    for idx, part in enumerate(str(value).split("\n")):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}[align]
        p.space_after = Pt(0)
        p.space_before = Pt(0)
        p.line_spacing = 1.05
        r = p.add_run()
        r.text = part
        r.font.name = font
        r.font.size = Pt(size / 2)
        r.font.bold = bold
        r.font.italic = italic
        r.font.color.rgb = rgb(color)
        if char_spacing:
            r._element.set("spc", str(char_spacing))
    return sh


def pill(slide, text, x, y, w, color="green", fill="mint", fs=25):
    rect(slide, x, y, w, 44, fill, radius=True)
    add_text(slide, text, x + 16, y + 3, w - 32, 36, fs, color, bold=True, valign="middle")


def dot_bullet(slide, text, x, y, w, fs=32, color="ink", dot_color="green", h=82, bold=False):
    oval(slide, x, y + 14, 13, 13, dot_color)
    add_text(slide, text, x + 30, y, w - 30, h, fs, color, bold=bold)


def line(slide, x1, y1, x2, y2, color="line", width=2):
    sh = slide.shapes.add_connector(1, Inches(inch(x1)), Inches(inch(y1)), Inches(inch(x2)), Inches(inch(y2)))
    sh.line.color.rgb = rgb(color)
    sh.line.width = Pt(width / 2)
    return sh


def arrow_box(slide, x, y, w, h, title, body, number=None, fill="white", title_color="dark", body_color="muted"):
    rect(slide, x, y, w, h, fill, line="line", radius=True)
    if number is not None:
        oval(slide, x + 22, y + 20, 48, 48, "mint")
        add_text(slide, str(number), x + 22, y + 23, 48, 38, 27, "green", bold=True, align="center", valign="middle")
        tx = x + 88
        tw = w - 112
    else:
        tx = x + 26
        tw = w - 52
    add_text(slide, title, tx, y + 22, tw, 55, 31, title_color, bold=True)
    add_text(slide, body, x + 26, y + 92, w - 52, h - 108, 27, body_color)


def picture(slide, path, x, y, w, h, alt="", crop=None):
    p = slide.shapes.add_picture(str(path), Inches(inch(x)), Inches(inch(y)), width=Inches(inch(w)), height=Inches(inch(h)))
    if crop:
        p.crop_left, p.crop_top, p.crop_right, p.crop_bottom = crop
    if alt:
        p._element._nvXxPr.cNvPr.set("descr", alt)
    return p


def footer(slide, num, dark=False):
    c = "D5E6DE" if dark else "line"
    t = "mint" if dark else "muted2"
    line(slide, 88, 1025, 1832, 1025, c, 1)
    add_text(slide, "DASTAK  /  VENTURETHON 2026", 92, 1036, 620, 28, 20, t, bold=True)
    add_text(slide, f"{num:02d}  /  12", 1690, 1036, 140, 28, 20, t, align="right")


def header(slide, num, title, subtitle=None, criterion=None):
    if criterion:
        pill(slide, criterion.upper(), 92, 54, min(850, max(390, len(criterion) * 17)), fs=22)
        y = 118
    else:
        y = 72
    add_text(slide, title, 92, y, 1700, 105, 64, "dark", bold=True)
    if subtitle:
        add_text(slide, subtitle, 96, y + 115, 1650, 44, 31, "muted")
    footer(slide, num)


def add_slide(prs, num, title, subtitle=None, criterion=None):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_bg(s)
    header(s, num, title, subtitle, criterion)
    return s


def add_cover(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_bg(s)
    oval(s, 1350, 45, 540, 540, "mint")
    oval(s, 1550, 540, 220, 220, "green2")
    rect(s, 900, 125, 840, 610, "mint2", radius=True)
    picture(s, ASSETS / "home.png", 915, 140, 810, 455, "Actual local Dastak home screen capture")
    rect(s, 915, 611, 810, 89, "white", line="line", radius=True)
    add_text(s, "REAL PRODUCT CAPTURE", 943, 628, 370, 32, 23, "green", bold=True)
    add_text(s, "Local app recording · 1920 × 1080", 943, 659, 700, 24, 19, "muted")
    add_text(s, "DASTAK", 105, 80, 500, 48, 34, "dark", bold=True)
    pill(s, "VENTURETHON 2026  ·  HACK N' CONNECT  ·  GIKI", 105, 166, 705, fs=21)
    add_text(s, "Make public\nopportunities easier\nto find and understand.", 105, 248, 795, 270, 71, "dark", bold=True)
    add_text(s, "AI-powered citizen assistance for Pakistan,\nfrom confusing notice to clearer next step.", 110, 560, 760, 104, 35, "muted")
    add_text(s, "Team Syntax Surgeons  ·  Members: [add names]", 110, 764, 735, 44, 28, "ink", bold=True)
    pill(s, "OFFICIAL THEME: CONFIRM WITH ORGANIZER", 110, 832, 570, color="dark", fill="gold_bg", fs=21)
    add_text(s, "Independent citizen guidance · Does not approve applications", 110, 897, 775, 52, 25, "muted")
    footer(s, 1)
    return s


def build_deck():
    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W_IN)
    prs.slide_height = Inches(SLIDE_H_IN)
    prs.core_properties.title = "Dastak — Venturethon 2026"
    prs.core_properties.subject = "Hackathon project pitch"
    prs.core_properties.author = "Syntax Surgeons"
    prs.core_properties.keywords = "Dastak, Venturethon, citizen assistance, Pakistan"
    add_cover(prs)

    # 2. Problem landscape
    s = add_slide(prs, 2, "Scattered information makes public help hard to access.",
                  "A useful programme can be difficult to find, interpret, and verify.")
    sources = [("SMS", "Short alerts"), ("PDF", "Long notices"), ("WEB", "Many portals"), ("SOCIAL", "Shared posts")]
    for i, (name, caption) in enumerate(sources):
        x = 95 + i * 350
        rect(s, x, 270, 300, 160, "white", line="line")
        oval(s, x + 22, 290, 62, 62, "mint")
        add_text(s, name[:2], x + 22, 300, 62, 40, 25, "green", bold=True, align="center", valign="middle")
        add_text(s, name, x + 105, 298, 170, 46, 33, "dark", bold=True)
        add_text(s, caption, x + 105, 354, 165, 40, 25, "muted")
    add_text(s, "↓", 770, 454, 70, 56, 46, "green", bold=True, align="center")
    rect(s, 185, 515, 1550, 250, "mint2", line="line")
    add_text(s, "THE CITIZEN HAS TO CONNECT THE DOTS", 235, 550, 800, 42, 27, "green", bold=True)
    steps = ["Find the\nright notice", "Decode terms\nand eligibility", "Check source\nand current status", "Work out the\nnext action"]
    for i, t in enumerate(steps):
        x = 235 + i * 368
        oval(s, x, 625, 46, 46, "green" if i == 3 else "blue")
        add_text(s, str(i + 1), x, 629, 46, 35, 24, "white" if i == 3 else "dark", bold=True, align="center", valign="middle")
        add_text(s, t, x + 62, 615, 265, 76, 29, "ink", bold=True)
        if i < 3:
            add_text(s, "→", x + 316, 625, 48, 46, 32, "muted2", bold=True, align="center")
    add_text(s, "Opportunity types: scholarships · financial aid · health · agriculture · jobs · small business support", 170, 842, 1570, 52, 27, "muted", align="center")

    # 3. Problem journey
    s = add_slide(prs, 3, "Notices arrive; a clear next step may not.",
                  "The friction is in the journey from announcement to confident action.")
    journey = [("01", "Announcement\nreceived", "SMS, image, PDF,\nwebsite or post"),
               ("02", "Information\nfragmented", "The source and details\nare spread out"),
               ("03", "Requirements\nunclear", "Eligibility, documents,\nand dates take work"),
               ("04", "Next action\nuncertain", "Hard to know what to\ntrust or do next")]
    for i, (n, title, body) in enumerate(journey):
        x = 95 + i * 445
        rect(s, x, 300, 385, 300, "white", line="line")
        pill(s, n, x + 24, 325, 80, fill="mint", fs=22)
        add_text(s, title, x + 25, 398, 335, 92, 39, "dark", bold=True)
        add_text(s, body, x + 25, 506, 335, 70, 28, "muted")
        if i < 3:
            add_text(s, "→", x + 390, 415, 52, 50, 34, "green", bold=True, align="center")
    rect(s, 95, 690, 1690, 120, "gold_bg", radius=True)
    add_text(s, "COMPOUNDING BARRIERS", 125, 713, 300, 36, 23, "dark", bold=True)
    add_text(s, "Complex official language   ·   Repeated searching   ·   Language and digital-literacy gaps   ·   Misleading links   ·   Missed deadlines", 430, 710, 1305, 74, 28, "ink", valign="middle")
    add_text(s, "No prevalence or impact percentage is asserted here; the repository contains no such measurement.", 100, 865, 1670, 40, 24, "muted2", italic=True)

    # 4. Solution flow
    s = add_slide(prs, 4, "Dastak turns a notice into a source-aware next step.",
                  "One guided workflow separates what the message says from what research can support.")
    flow = [
        ("Share", "Paste text or upload\nan image / PDF"),
        ("Review", "OCR extracts text;\ncitizen can edit it"),
        ("Explain", "AI returns structured\nfacts and unknowns"),
        ("Research", "Search finds source\ncandidates; pages may be inspected"),
        ("Act", "Read eligibility,\ndocuments and next steps"),
    ]
    for i, (title, body) in enumerate(flow):
        x = 90 + i * 365
        arrow_box(s, x, 310, 310, 265, title, body, i + 1, fill="white")
        if i < len(flow) - 1:
            add_text(s, "→", x + 317, 404, 47, 48, 32, "green", bold=True, align="center")
    rect(s, 92, 653, 1688, 168, "mint2", line="line")
    add_text(s, "THE BOUNDARY", 124, 681, 270, 40, 27, "green", bold=True)
    add_text(s, "Dastak helps people understand and find information. It does not decide eligibility, approve benefits, or submit an application.", 416, 676, 1290, 72, 31, "dark", bold=True)
    add_text(s, "Official-source evidence and uncertainty stay visible; a search result alone is never a guarantee.", 416, 758, 1240, 46, 26, "muted")

    # 5. Feature truth table with real screenshot
    s = add_slide(prs, 5, "A working product surface, with clear configuration boundaries.",
                  "Repository snapshot: implemented code, captured local demo, and future plans are labeled separately.")
    cols = [(95, "IN THE REPOSITORY", "green"), (690, "CONFIGURATION-DEPENDENT", "gold"), (1285, "FUTURE ENHANCEMENTS", "muted")]
    for x, title, c in cols:
        rect(s, x, 235, 540, 45, "mint" if c == "green" else ("gold_bg" if c == "gold" else "blue"))
        add_text(s, title, x + 18, 244, 505, 28, 22, c, bold=True)
    left = ["Text and SMS explanation", "Image / PDF upload and editable OCR", "Structured AI answer with unknowns", "Public source research and candidate labels", "Discover filters, saved items, dashboard", "Admin review and verification workflow"]
    mid = ["OpenRouter, Tavily, and Supabase credentials", "Private Supabase Storage and PostgreSQL", "Urdu / English / Pashto response choices", "Piper TTS code exists; disabled by default", "Captured run shows Tesseract fallback OCR"]
    right = ["Mobile application", "Deadline notifications", "More regional languages", "Background document jobs and caching", "More official source coverage"]
    for i, t in enumerate(left): dot_bullet(s, t, 105, 310 + i * 72, 520, fs=25, h=58)
    for i, t in enumerate(mid): dot_bullet(s, t, 700, 310 + i * 82, 520, fs=25, dot_color="gold", h=72)
    for i, t in enumerate(right): dot_bullet(s, t, 1295, 310 + i * 82, 500, fs=25, dot_color="muted2", h=72)
    rect(s, 1284, 720, 540, 286, "white", line="line")
    picture(s, ASSETS / "discover_list.png", 1298, 720, 510, 286, "Actual Dastak Discover page with region and category filters")
    add_text(s, "Event-period contributions are not identified by repository inspection; confirm before pitching.", 96, 935, 1110, 38, 23, "muted2", italic=True)

    # 6. Technical architecture
    s = add_slide(prs, 6, "A server-side pipeline separates data and evidence.",
                  "Auth, OCR, research, and response checks run through the backend.", criterion="Judging criterion 1 · Technical Implementation")
    # main flow row
    stages = [
        (95, "CITIZEN UI", "Next.js · TypeScript\nTailwind CSS"),
        (460, "FASTAPI", "Auth · validation\nPydantic · SQLAlchemy"),
        (825, "DOCUMENT", "PyMuPDF · PaddleOCR\nTesseract fallback"),
        (1190, "EVIDENCE", "OpenRouter schema\nTavily + page inspect"),
        (1550, "GUIDANCE", "Facts · sources\nunknowns · next step"),
    ]
    for i, (x, title, body) in enumerate(stages):
        rect(s, x, 285, 285, 175, "white", line="line")
        pill(s, title, x + 19, 305, 210, fs=21)
        add_text(s, body, x + 20, 368, 250, 72, 25, "ink", bold=True)
        if i < 4:
            add_text(s, "→", x + 291, 345, 68, 50, 34, "green", bold=True, align="center")
    rect(s, 95, 530, 1730, 190, "mint2", line="line")
    add_text(s, "DATA & IDENTITY", 125, 552, 330, 38, 25, "green", bold=True)
    data = [("Supabase Auth", "Browser sessions"), ("PostgreSQL", "Profiles, chats, opportunities"), ("Private Storage", "Citizen uploads; ownership checks"), ("Redis", "Optional shared limits")]
    for i, (a, b) in enumerate(data):
        x = 125 + i * 410
        rect(s, x, 610, 370, 78, "white", line="line")
        add_text(s, a, x + 16, 619, 338, 31, 27, "dark", bold=True)
        add_text(s, b, x + 16, 654, 338, 28, 21, "muted")
    rect(s, 95, 770, 1730, 145, "gold_bg")
    add_text(s, "TRUST CONTROLS", 125, 791, 265, 34, 23, "dark", bold=True)
    add_text(s, "PII pattern masking before LLM calls  ·  provider secrets stay backend-only  ·  search candidates are not auto-published  ·  OCR currently runs synchronously", 392, 786, 1390, 76, 25, "ink")
    add_text(s, "Stack is verified from source and configuration; this review did not retest live services or credentials.", 97, 936, 1710, 38, 22, "muted2", italic=True)

    # 7. Originality
    s = add_slide(prs, 7, "The differentiation is the combined journey.",
                  "Document understanding, opportunity discovery, and source-aware next steps.", criterion="Judging criterion 2 · Originality")
    rect(s, 100, 260, 760, 510, "white", line="line")
    rect(s, 100, 260, 760, 78, "blue", radius=True)
    add_text(s, "MANUAL ROUTE", 136, 280, 640, 42, 29, "ink", bold=True)
    for i, t in enumerate(["Open several sites and files", "Translate official wording into a checklist", "Compare eligibility, dates, documents", "Decide which source to trust"]):
        dot_bullet(s, t, 145, 385 + i * 82, 660, fs=29, dot_color="muted2", h=62)
    rect(s, 1005, 260, 815, 510, "mint2", line="line")
    rect(s, 1005, 260, 815, 78, "green", radius=True)
    add_text(s, "DASTAK ROUTE", 1041, 280, 700, 42, 29, "white", bold=True)
    for i, t in enumerate(["Start with the notice or question", "Review and edit extracted text", "See a structured explanation and unknowns", "Inspect linked sources and next steps"]):
        dot_bullet(s, t, 1050, 385 + i * 82, 700, fs=29, dot_color="green", h=62)
    rect(s, 220, 835, 1480, 70, "white", line="line")
    add_text(s, "Core combination: document understanding + public-source research + citizen-friendly guidance.", 260, 849, 1400, 42, 29, "dark", bold=True, align="center")

    # 8. Usefulness and target groups
    s = add_slide(prs, 8, "Different needs. One path to clearer guidance.",
                  "Target users span education, household support, agriculture, work, and enterprise.", criterion="Judging criterion 3 · Real-world Usefulness")
    groups = [
        (95, 280, "STUDENTS", "Scholarships and\neducation support", "S"),
        (690, 280, "HOUSEHOLDS", "Financial aid and\nhealth programmes", "H"),
        (1285, 280, "FARMERS", "Agricultural support\nand subsidies", "F"),
        (95, 565, "JOB SEEKERS", "Recruitment, training,\nand public services", "J"),
        (690, 565, "SMALL BUSINESS", "Entrepreneurship\nand public programmes", "B"),
        (1285, 565, "ALL CITIZENS", "People receiving notices\nwith limited digital literacy", "A"),
    ]
    for x, y, title, body, icon in groups:
        rect(s, x, y, 540, 225, "white", line="line")
        oval(s, x + 26, y + 32, 70, 70, "mint")
        add_text(s, icon, x + 26, y + 40, 70, 54, 34, "green", bold=True, align="center", valign="middle")
        add_text(s, title, x + 122, y + 39, 380, 40, 28, "green", bold=True)
        add_text(s, body, x + 122, y + 96, 380, 94, 30, "dark", bold=True)
    add_text(s, "Expected value: less manual searching, clearer requirements, and a more informed next step.", 165, 865, 1590, 48, 29, "muted", align="center")
    add_text(s, "Impact, adoption, and customer validation are not measured in the inspected repository.", 165, 917, 1590, 34, 22, "muted2", italic=True, align="center")

    # 9. Accessibility
    s = add_slide(prs, 9, "Clear inputs and answers make Dastak easier to use.",
                  "Language choice, editable OCR text, and visible unknowns support more people.", criterion="Judging criterion 4 · Accessibility")
    rect(s, 94, 265, 840, 520, "white", line="line")
    picture(s, ASSETS / "ask_capture.png", 108, 279, 810, 456, "OCR text review captured from a fictional Dastak demo notice")
    add_text(s, "CAPTURED DEMO · FICTIONAL NOTICE · TESSERACT FALLBACK", 118, 748, 790, 28, 20, "green", bold=True)
    right_items = [
        ("Response language", "Urdu, English, and Pashto options in assistant flow", "green"),
        ("Image and PDF input", "Text extraction is editable before analysis", "green"),
        ("Uncertainty cues", "Missing eligibility or dates stay visible", "green"),
        ("Piper speech", "Code is present; service is off unless configured", "gold"),
    ]
    for i, (title, body, col) in enumerate(right_items):
        y = 280 + i * 138
        rect(s, 1000, y, 810, 118, "mint2" if col == "green" else "gold_bg", radius=True)
        add_text(s, title, 1030, y + 17, 750, 36, 27, col, bold=True)
        add_text(s, body, 1030, y + 58, 750, 47, 25, "ink")
    add_text(s, "Planned: broader language coverage and voice-first use. No formal accessibility audit is recorded.", 1010, 861, 790, 62, 24, "muted2", italic=True)

    # 10. UX evidence
    s = add_slide(prs, 10, "A guided interface keeps evidence easy to review.",
                  "Input, explanation, research labels, and follow-up all have a visible place.", criterion="Judging criterion 5 · UI / UX")
    rect(s, 92, 250, 835, 720, "white", line="line")
    add_text(s, "ASK DASTAK  ·  FICTIONAL INPUT", 120, 260, 770, 30, 25, "green", bold=True)
    picture(s, ASSETS / "ask_result.png", 112, 298, 795, 660,
            "Real application capture with fictional notice explanation and OCR review", crop=(0.16, 0, 0.16, 0))
    rect(s, 993, 250, 835, 720, "white", line="line")
    add_text(s, "SOURCE SEARCH  ·  CANDIDATES ONLY", 1020, 260, 770, 30, 25, "green", bold=True)
    picture(s, ASSETS / "source_search.png", 1013, 298, 795, 660,
            "Actual local research screen labeling results as unverified candidates", crop=(0.16, 0, 0.16, 0))
    add_text(s, "No measured speed or time-saving claim. Discover filters are shown on slide 5; check current programme details at the official source.", 96, 980, 1720, 32, 22, "muted2", italic=True)

    # 11. Scale and limitations
    s = add_slide(prs, 11, "Scale depends on source coverage and stronger operations.",
                  "Grow from a dated location baseline toward fresher, broader public information.", criterion="Judging criterion 6 · Potential to Scale")
    rect(s, 95, 255, 555, 350, "white", line="line")
    pill(s, "BASELINE IN REPOSITORY", 120, 280, 350, fs=21)
    add_text(s, "Pakistan-first\nopportunity catalogue", 120, 350, 460, 95, 37, "dark", bold=True)
    add_text(s, "PBS 2023 location baseline: five provinces + ICT. AJK and GB are top-level only in the checked-in data.", 120, 475, 475, 100, 27, "muted")
    rect(s, 680, 255, 555, 350, "mint2", line="line")
    pill(s, "NEXT BUILD", 705, 280, 220, fs=21)
    add_text(s, "Improve source\nfreshness and load", 705, 350, 470, 95, 37, "dark", bold=True)
    add_text(s, "Background OCR / research jobs, source refresh schedules, caching, and monitoring are roadmap items.", 705, 475, 475, 100, 27, "muted")
    rect(s, 1265, 255, 555, 350, "white", line="line")
    pill(s, "FUTURE REACH", 1290, 280, 235, fs=21)
    add_text(s, "More regions,\nlanguages, and access", 1290, 350, 470, 95, 37, "dark", bold=True)
    add_text(s, "More official sources, regional languages, mobile access, reminders, and public-service partnerships.", 1290, 475, 475, 100, 27, "muted")
    rect(s, 95, 660, 1725, 220, "gold_bg")
    add_text(s, "TWO RISKS TO MANAGE", 125, 685, 400, 37, 25, "dark", bold=True)
    add_text(s, "AI may misread a notice  →  show source-backed facts, uncertainty, and reviewable OCR.\nWeb pages may be stale or unavailable  →  show retrieval dates, link sources, and keep human/admin review.", 125, 742, 1635, 112, 28, "ink")
    add_text(s, "OCR is synchronous today; Celery is not configured in this phase.", 102, 922, 1680, 34, 23, "muted2", italic=True)

    # 12. Criteria and close
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_bg(s, "dark")
    add_text(s, "DASTAK  /  SIX CRITERIA", 94, 58, 1000, 42, 26, "mint", bold=True)
    add_text(s, "A practical, source-aware guide to public opportunity.", 94, 108, 1720, 80, 55, "white", bold=True)
    criteria = [
        ("Technical Implementation", "OCR, structured AI, research, and protected user services."),
        ("Originality", "Document understanding meets public-opportunity discovery."),
        ("Real-world Usefulness", "Helps citizens understand what may apply and what to do next."),
        ("Accessibility", "Multiple input types and response-language choices."),
        ("UI / UX", "A guided flow with editable text, source labels, and clear unknowns."),
        ("Potential to Scale", "Coverage, languages, and source operations can expand over time."),
    ]
    for i, (title, body) in enumerate(criteria):
        col, row = i % 3, i // 3
        x, y = 95 + col * 595, 236 + row * 200
        rect(s, x, y, 555, 165, "white", radius=True)
        oval(s, x + 22, y + 24, 48, 48, "mint")
        add_text(s, str(i + 1), x + 22, y + 28, 48, 37, 24, "green", bold=True, align="center", valign="middle")
        add_text(s, title, x + 88, y + 25, 435, 42, 25, "dark", bold=True)
        add_text(s, body, x + 26, y + 89, 500, 60, 22, "muted")
    rect(s, 95, 678, 1725, 205, "green", radius=True)
    add_text(s, "Less confusion. More clarity. A better-informed next step.", 132, 711, 1190, 62, 37, "white", bold=True)
    add_text(s, "Thank you  ·  Questions", 132, 798, 680, 47, 31, "white", bold=True)
    add_text(s, "Theme and official criterion wording: confirm with the organizer. Event-period work: confirm with the team.", 860, 798, 900, 50, 22, "white")
    footer(s, 12, dark=True)

    prs.save(PPTX_OUT)
    return prs


# PDF rendering uses the same copy, coordinates, colors, and screenshot assets.
class PDFPainter:
    def __init__(self, c):
        self.c = c
        self.scale = 1

    def rect(self, x, y, w, h, fill="white", stroke=None, radius=16):
        x, y, w, h = x*self.scale, y*self.scale, w*self.scale, h*self.scale
        c = self.c
        c.saveState()
        if fill is not None:
            c.setFillColor(HexColor(hx(fill)))
        if stroke:
            c.setStrokeColor(HexColor(hx(stroke)))
            c.setLineWidth(0.65)
        else:
            c.setStrokeColor(HexColor(hx(fill or "white")))
        c.roundRect(x/2, (H-y-h)/2, w/2, h/2, radius/2, fill=1 if fill else 0, stroke=1 if stroke else 0)
        c.restoreState()

    def oval(self, x, y, w, h, fill="green"):
        x, y, w, h = x*self.scale, y*self.scale, w*self.scale, h*self.scale
        self.c.saveState()
        self.c.setFillColor(HexColor(hx(fill)))
        self.c.ellipse(x/2, (H-y-h)/2, (x+w)/2, (H-y)/2, stroke=0, fill=1)
        self.c.restoreState()

    def line(self, x1, y1, x2, y2, color="line", width=1):
        x1, y1, x2, y2 = x1*self.scale, y1*self.scale, x2*self.scale, y2*self.scale
        self.c.saveState()
        self.c.setStrokeColor(HexColor(hx(color)))
        self.c.setLineWidth(width/2)
        self.c.line(x1/2, (H-y1)/2, x2/2, (H-y2)/2)
        self.c.restoreState()

    def text(self, value, x, y, w, h, size=32, color="ink", bold=False,
             align="left", italic=False, valign="top"):
        x, y, w, h = x*self.scale, y*self.scale, w*self.scale, h*self.scale
        face = "Helvetica-Bold" if bold else "Helvetica-Oblique" if italic else "Helvetica"
        style = ParagraphStyle("p", fontName=face, fontSize=size/2, leading=(size/2)*1.08,
                               textColor=HexColor(hx(color)), alignment={"left":0,"center":1,"right":2}[align],
                               spaceAfter=0, spaceBefore=0)
        raw = escape(str(value)).replace("&lt;br/&gt;", "<br/>").replace("\n", "<br/>")
        p = Paragraph(raw, style)
        aw, ah = p.wrap(w/2, h/2)
        yy = (H-y-h)/2
        if valign == "middle":
            yy += max(0, (h/2-ah)/2)
        elif valign == "bottom":
            yy += max(0, (h/2-ah))
        p.drawOn(self.c, x/2, yy)

    def image(self, path, x, y, w, h, crop=None):
        x, y, w, h = x*self.scale, y*self.scale, w*self.scale, h*self.scale
        iw, ih = Image.open(path).size
        l,t,r,b = crop or (0,0,0,0)
        sw, sh = iw*(1-l-r), ih*(1-t-b)
        scale = max((w/2)/sw, (h/2)/sh)
        draw_w, draw_h = iw*scale*2, ih*scale*2
        dx = x - l*draw_w
        dy = y - t*draw_h
        c = self.c
        c.saveState()
        p = c.beginPath()
        p.rect(x/2, (H-y-h)/2, w/2, h/2)
        c.clipPath(p, stroke=0, fill=0)
        c.drawImage(str(path), dx/2, (H-dy-draw_h)/2, draw_w/2, draw_h/2, preserveAspectRatio=True, mask="auto")
        c.restoreState()

    def pill(self, text, x, y, w, fill="mint", fg="green", fs=23):
        self.rect(x,y,w,44,fill,radius=22)
        self.text(text,x+16,y+3,w-32,36,fs,fg,bold=True,valign="middle")

    def footer(self, num, dark=False):
        old_scale = self.scale
        self.scale = 1
        self.line(88,1025,1832,1025,"line" if not dark else "line",1)
        self.text("DASTAK  /  VENTURETHON 2026",92,1036,620,28,20,"muted2" if not dark else "mint",bold=True)
        self.text(f"{num:02d}  /  12",1690,1036,140,28,20,"muted2" if not dark else "mint",align="right")
        self.scale = old_scale


def render_pdf():
    c = canvas.Canvas(str(PDF_OUT), pagesize=(960, 540), pageCompression=1)
    c.setTitle("Dastak — Venturethon 2026")
    c.setAuthor("Syntax Surgeons")
    p = PDFPainter(c)
    # A clean, consistent designed handoff PDF. Individual slides are rendered
    # from the same layout plan below to keep the editable deck and PDF aligned.
    # Raster visuals are real local app captures; all other copy remains selectable.
    for i in range(12):
        c.setFillColor(HexColor(hx("paper" if i != 11 else "dark")))
        c.rect(0,0,960,540,stroke=0,fill=1)
        # Each page is generated from compact slide-specific content definitions.
        render_pdf_slide(p, i+1)
        c.showPage()
    c.save()


def render_pdf_slide(p: PDFPainter, num: int):
    p.scale = 2
    # Layout counterparts to the editable PowerPoint shapes; point scale is 1/2 of px.
    titles = {
        2:"Scattered information makes public help hard to access.",
        3:"Notices arrive; a clear next step may not.",
        4:"Dastak turns a notice into a source-aware next step.",
        5:"A working product surface, with clear configuration boundaries.",
        6:"A server-side pipeline separates data and evidence.",
        7:"The differentiation is the combined journey.",
        8:"Different needs. One path to clearer guidance.",
        9:"Clear inputs and answers make Dastak easier to use.",
        10:"A guided interface keeps evidence easy to review.",
        11:"Scale depends on source coverage and stronger operations.",
    }
    c = p.c
    if num == 1:
        p.oval(675,20,270,270,"mint")
        p.rect(450,62,420,305,"mint2",radius=20)
        p.image(ASSETS/"home.png",457,70,405,228)
        p.rect(457,306,405,44,"white",stroke="line",radius=12)
        p.text("REAL PRODUCT CAPTURE",471,313,260,18,23,"green",bold=True)
        p.text("Local app recording · 1920 × 1080",471,330,350,16,19,"muted")
        p.text("DASTAK",53,40,250,28,34,"dark",bold=True)
        p.pill("VENTURETHON 2026  ·  HACK N' CONNECT  ·  GIKI",53,83,353,fs=21)
        p.text("Make public<br/>opportunities easier<br/>to find and understand.",53,124,398,140,71,"dark",bold=True)
        p.text("AI-powered citizen assistance for Pakistan,<br/>from confusing notice to clearer next step.",55,280,380,58,35,"muted")
        p.text("Team Syntax Surgeons · Members: [add names]",55,382,370,30,27,"ink",bold=True)
        p.pill("OFFICIAL THEME: CONFIRM WITH ORGANIZER",55,416,285,"gold_bg","dark",21)
        p.text("Independent citizen guidance · Does not approve applications",55,457,390,30,25,"muted")
        p.footer(1); return
    title = titles.get(num, "")
    criterion = {6:"JUDGING CRITERION 1 · TECHNICAL IMPLEMENTATION",7:"JUDGING CRITERION 2 · ORIGINALITY",8:"JUDGING CRITERION 3 · REAL-WORLD USEFULNESS",9:"JUDGING CRITERION 4 · ACCESSIBILITY",10:"JUDGING CRITERION 5 · UI / UX",11:"JUDGING CRITERION 6 · POTENTIAL TO SCALE"}.get(num)
    if criterion:
        p.pill(criterion,46,27, min(440,max(200,len(criterion)*7.8)),fs=21)
        y=59
    else: y=36
    p.text(title,46,y,870,50,64,"dark",bold=True)
    p.text({2:"A useful programme can be difficult to find, interpret, and verify.",3:"The friction is in the journey from announcement to confident action.",4:"One guided workflow separates what the message says from what research can support.",5:"Repository snapshot: implemented code, captured local demo, and future plans are labeled separately.",6:"Auth, OCR, research, and response checks run through the backend.",7:"Document understanding, opportunity discovery, and source-aware next steps.",8:"Target users span education, household support, agriculture, work, and enterprise.",9:"Language choice, editable OCR text, and visible unknowns support more people.",10:"Input, explanation, research labels, and follow-up all have a visible place.",11:"Grow from a dated location baseline toward fresher, broader public information."}.get(num,""),49,y+57.5,830,22,30,"muted")
    # Use compact, readable visual summaries in the PDF companion. PPTX remains the master editable file.
    if num == 2:
        for i,(a,b) in enumerate([("SMS","Short alerts"),("PDF","Long notices"),("WEB","Many portals"),("SOCIAL","Shared posts")]):
            x=47+i*174
            p.rect(x,145,150,80,"white","line")
            p.oval(x+12,160,32,32,"mint"); p.text(a,x+16,166,26,19,22,"green",bold=True,align="center")
            p.text(b,x+55,169,90,22,24,"muted",bold=True)
        p.rect(90,260,780,120,"mint2","line")
        p.text("THE CITIZEN HAS TO CONNECT THE DOTS",118,278,700,25,25,"green",bold=True)
        for i,t in enumerate(["Find the right notice","Decode terms and eligibility","Check source and status","Work out next action"]):
            p.oval(118+i*182,325,24,24,"green" if i==3 else "blue")
            p.text(str(i+1),124+i*182,328,12,15,20,"white" if i==3 else "dark",bold=True)
            p.text(t,150+i*182,319,150,42,22,"ink",bold=True)
        p.text("Opportunity types: scholarships · financial aid · health · agriculture · jobs · small business support",90,416,780,35,24,"muted",align="center")
    elif num == 3:
        for i,(a,b) in enumerate([("Announcement received","SMS, image, PDF, site or post"),("Information fragmented","Sources and details spread out"),("Requirements unclear","Eligibility, documents and dates"),("Next action uncertain","Hard to know what to trust")]):
            x=47+i*219
            p.rect(x,152,190,140,"white","line")
            p.pill(f"0{i+1}",x+12,164,42,fs=20)
            p.text(a,x+13,202,163,42,29,"dark",bold=True)
            p.text(b,x+13,249,164,33,21,"muted")
            if i<3:p.text("→",x+193,210,24,30,28,"green",bold=True,align="center")
        p.rect(47,335,855,70,"gold_bg")
        p.text("COMPOUNDING BARRIERS",62,350,170,25,21,"dark",bold=True)
        p.text("Language · repeated searching · digital literacy · misleading links · missed deadlines",245,349,645,34,24,"ink")
        p.text("No prevalence or impact percentage is asserted; the repository contains no such measurement.",49,444,840,30,22,"muted2",italic=True)
    elif num == 4:
        for i,(a,b) in enumerate([("Share","Paste text or upload image/PDF"),("Review","OCR extract; edit text"),("Explain","Facts and unknowns"),("Research","Source candidates/pages"),("Act","Documents and next step")]):
            x=45+i*177
            p.rect(x,165,157,135,"white","line")
            p.oval(x+12,177,28,28,"mint"); p.text(str(i+1),x+12,182,28,18,21,"green",bold=True,align="center")
            p.text(a,x+15,216,130,28,28,"dark",bold=True)
            p.text(b,x+15,253,128,38,21,"muted")
            if i<4:p.text("→",x+158,218,19,25,25,"green",bold=True)
        p.rect(48,335,852,88,"mint2","line")
        p.text("THE BOUNDARY",64,352,150,24,23,"green",bold=True)
        p.text("Dastak explains and guides; it does not decide eligibility, approve benefits, or submit an application.",230,347,650,40,27,"dark",bold=True)
        p.text("Official-source evidence and uncertainty stay visible; a search result is not a guarantee.",230,390,650,28,23,"muted")
    elif num == 5:
        groups=[("IN THE REPOSITORY",["Text / SMS explanation","Image and PDF OCR","Structured AI + unknowns","Source candidate search","Discover, saved items, admin review"],"green"),("CONFIGURATION-DEPENDENT",["OpenRouter / Tavily / Supabase","Piper code present; disabled by default","Demo used Tesseract fallback"],"gold"),("FUTURE",["Mobile app","More languages","Deadline reminders","Background OCR and caching"],"muted")]
        for i,(title,items,col) in enumerate(groups):
            x=47+i*292
            p.rect(x,151,270,35,"mint" if col=="green" else "gold_bg" if col=="gold" else "blue")
            p.text(title,x+9,158,252,22,20,col,bold=True)
            for j,item in enumerate(items):
                p.oval(x+9,207+j*42,8,8,"green" if col=="green" else "gold" if col=="gold" else "muted2")
                p.text(item,x+24,199+j*42,236,34,22,"ink")
        p.image(ASSETS/"discover_list.png",642,351,270,152)
        p.text("DISCOVER FILTERS · LOCAL CAPTURE",648,503,260,24,18,"green",bold=True)
        p.text("Event-period contributions are not identified; confirm with the team.",48,460,560,32,20,"muted2",italic=True)
    elif num == 6:
        for i,(a,b) in enumerate([("CITIZEN UI","Next.js · TypeScript"),("FASTAPI","Auth · validation"),("DOCUMENT","PyMuPDF · PaddleOCR / Tesseract"),("EVIDENCE","OpenRouter · Tavily"),("GUIDANCE","Facts · sources · unknowns")]):
            x=46+i*180
            p.rect(x,155,158,94,"white","line")
            p.text(a,x+9,168,140,23,21,"green",bold=True)
            p.text(b,x+9,200,140,38,20,"ink",bold=True)
            if i<4:p.text("→",x+158,187,22,22,23,"green",bold=True)
        p.rect(47,280,865,100,"mint2","line")
        p.text("DATA & IDENTITY",63,296,230,23,23,"green",bold=True)
        p.text("Supabase Auth  ·  PostgreSQL  ·  private Storage  ·  optional Redis",63,335,825,30,24,"dark",bold=True)
        p.rect(47,400,865,80,"gold_bg")
        p.text("PII masking before LLM · backend-only provider keys · no automatic source publication · OCR is synchronous today",64,424,830,40,23,"ink")
    elif num == 7:
        for x,title,items,fill in [(48,"MANUAL ROUTE",["Open many sites and files","Decode official wording","Compare dates and documents","Decide what to trust"],"white"),(495,"DASTAK ROUTE",["Start from notice or question","Review and edit extracted text","See facts and unknowns","Inspect sources and next steps"],"mint2")]:
            p.rect(x,151,410,260,fill,"line")
            p.rect(x,151,410,42,"green" if title.startswith("DASTAK") else "blue")
            p.text(title,x+18,160,374,25,25,"white" if title.startswith("DASTAK") else "ink",bold=True)
            for j,t in enumerate(items):
                p.oval(x+20,221+j*43,10,10,"green")
                p.text(t,x+42,211+j*43,340,34,24,"ink")
        p.text("Workflow integration is the distinction; this deck makes no claim that similar tools do not exist.",72,444,815,31,22,"muted2",italic=True)
    elif num == 8:
        for i,(a,b) in enumerate([("Students","Scholarships"),("Households","Aid and health"),("Farmers","Agriculture"),("Job seekers","Recruitment"),("Small business","Public programmes"),("Citizens","Notices and services")]):
            col,row=i%3,i//3; x=48+col*292; y=156+row*130
            p.rect(x,y,270,108,"white","line");p.oval(x+14,y+20,34,34,"mint")
            p.text(a,x+60,y+18,190,25,23,"green",bold=True);p.text(b,x+60,y+51,190,35,23,"dark",bold=True)
        p.text("Expected value: less manual searching, clearer requirements, a more informed next step.",85,436,790,30,24,"muted",align="center")
        p.text("Impact, adoption, and customer validation are not measured in this repository.",86,465,790,25,20,"muted2",italic=True,align="center")
    elif num == 9:
        p.image(ASSETS/"ask_capture.png",48,145,410,231)
        p.text("FICTIONAL NOTICE · TESSERACT FALLBACK",54,381,400,24,17,"green",bold=True)
        for i,(a,b) in enumerate([("Response languages","Urdu · English · Pashto"),("Image / PDF","Editable OCR text"),("Uncertainty","Missing details shown"),("Piper speech","Code exists; off by default")]):
            y=148+i*80;p.rect(488,y,420,67,"mint2" if i<3 else "gold_bg")
            p.text(a,504,y+8,380,21,22,"green" if i<3 else "gold",bold=True);p.text(b,504,y+34,380,23,20,"ink")
        p.text("Planned: broader languages and voice-first use. No formal accessibility audit is recorded.",495,480,405,35,18,"muted2",italic=True)
    elif num == 10:
        p.image(ASSETS/"ask_result.png",48,145,410,300, crop=(0.16,0,0.16,0))
        p.text("ASK DASTAK · FICTIONAL INPUT",53,450,390,25,21,"green",bold=True)
        p.image(ASSETS/"source_search.png",495,145,410,300, crop=(0.16,0,0.16,0))
        p.text("SOURCE SEARCH · CANDIDATES",500,450,390,25,21,"green",bold=True)
        p.text("No measured speed or time-saving claim. Check current details at the official source.",50,481,855,24,19,"muted2",italic=True)
    elif num == 11:
        for i,(tag,head,body) in enumerate([("BASELINE","Catalogue + location data","PBS 2023 baseline; AJK / GB district detail absent"),("NEXT BUILD","Source freshness + load","Background work, cache, monitoring"),("FUTURE REACH","More access + coverage","Languages, mobile, reminders, partners")]):
            x=47+i*292;p.rect(x,151,270,168,"white" if i!=1 else "mint2","line");p.pill(tag,x+12,162,205,fs=18)
            p.text(head,x+13,212,242,42,28,"dark",bold=True);p.text(body,x+13,259,242,52,21,"muted")
        p.rect(47,353,865,92,"gold_bg")
        p.text("AI misreads → evidence, uncertainty, OCR review.  Stale pages → source dates and human/admin review.",62,376,830,47,23,"ink")
        p.text("OCR runs synchronously today; Celery is not configured.",49,465,830,24,20,"muted2",italic=True)
    elif num == 12:
        p.text("DASTAK  /  SIX CRITERIA",47,28,600,26,26,"mint",bold=True)
        p.text("A practical, source-aware guide to public opportunity.",47,60,865,48,53,"white",bold=True)
        crit=[("Technical Implementation","OCR, AI, research, and protected services"),("Originality","Document understanding + opportunity discovery"),("Real-world Usefulness","Understand what may apply and what is next"),("Accessibility","Multiple inputs and response languages"),("UI / UX","Guided flow, sources, and visible unknowns"),("Potential to Scale","Expand regions, languages, and sources")]
        for i,(a,b) in enumerate(crit):
            col,row=i%3,i//3;x=47+col*298;y=125+row*100
            p.rect(x,y,278,83,"white",radius=14)
            p.oval(x+11,y+14,24,24,"mint");p.text(str(i+1),x+16,y+18,14,15,18,"green",bold=True)
            p.text(a,x+45,y+14,222,25,20,"dark",bold=True);p.text(b,x+14,y+46,250,34,17,"muted")
        p.rect(47,345,865,92,"green")
        p.text("Less confusion. More clarity. A better-informed next step.",65,361,820,33,33,"white",bold=True)
        p.text("Thank you · Questions",65,403,335,25,27,"white",bold=True)
        p.text("Theme, criteria wording, and event-period contributions: confirm.",420,405,470,24,19,"white")
    p.footer(num, dark=(num == 12))


def write_notes():
    notes = """# Dastak — Venturethon 2026 Speaker Notes

## Before presenting: confirm these items

- **Official event theme:** The public NETRONiX Hack n' Connect page confirms Venturethon's prototype focus but does not publish an event theme. Do not claim theme alignment until the organizer confirms the official wording. Source: https://www.netronixgiki.com/
- **Judging criteria:** The six headings in slide 12 use the names supplied in the project brief. Confirm their exact punctuation and order against the official rulebook before presenting.
- **Project chronology:** Repository inspection shows what exists in this snapshot, not when each component was created. Confirm which components predate the event and which work was completed during it. This deck makes no claim that existing code was built during Venturethon.
- **Team details:** “Syntax Surgeons” is taken from the repository folder/team context. Replace member placeholders with the registered team member names.
- **Live services:** The repository configures OpenRouter, Tavily, Supabase, PostgreSQL, and private storage paths. This presentation review did not test those live services or credentials. Treat external-provider behavior as configuration-dependent.

## Slide-by-slide notes

### 1. Meet Dastak
Dastak is an independent citizen-assistance platform for Pakistan. It helps users understand public notices and find assistance opportunities. It does not approve benefits or submit applications. The screen is an actual local app capture. Add registered member names and verify the official theme before the pitch.

### 2. The information landscape
Public opportunity information can appear as SMS, PDFs, websites, and social posts. Dastak addresses the effort to locate, interpret, and verify those details. No statistic is asserted because the repository contains no prevalence study or customer survey.

### 3. The citizen journey
Explain the common design problem: a message arrives, details are fragmented, requirements are hard to interpret, and the next action is uncertain. Avoid presenting this as a measured funnel or claiming a quantified number of missed applications.

### 4. The solution
Walk through input, OCR, user review, structured explanation, optional research, and next-step guidance. The backend separates extracted facts, source-supported facts, AI inferences, and unknowns. A search result does not establish programme authenticity, current status, eligibility, or approval.

### 5. What exists now
Features marked “in the repository” are visible in the codebase. A local recording summary reports a generated assistant response, a source-search result set, and a captured Tesseract fallback run using a fictional notice. The Discover screenshot shows filters. Live integrations still depend on valid service configuration. Piper code exists, but `PIPER_ENABLED` defaults to false. Mobile apps, notifications, broader language coverage, queues, and caching are future plans. Do not describe these as shipped.

### 6. Technical implementation
The frontend uses Next.js, TypeScript, and Tailwind CSS. FastAPI handles protected APIs, authorization, database and storage access, OCR, provider calls, and admin checks. PyMuPDF extracts embedded PDF text; PaddleOCR is primary for image/scanned content where available, with Tesseract fallback. OpenRouter responses are validated against a structured Pydantic schema. Tavily results retain source metadata; official-domain pages can be inspected, but a domain alone is not verification. Supabase provides Auth, PostgreSQL, and private Storage; Redis is optional. PII masking covers common Pakistan-specific CNIC, phone, IBAN/account, and email patterns before external AI calls; it is not a guarantee that every sensitive detail is found. OCR is synchronous today; Celery is not configured in this phase.

### 7. Originality
Position the distinction as the combination of document understanding, opportunity discovery, source evidence, and structured next steps. Do not say that no comparable service exists unless separate market research supports it.

### 8. Real-world usefulness
Describe students, households, farmers, job seekers, small businesses, and citizens with limited digital literacy as target audiences and use cases. Expected benefits are plausible product goals, not measured outcomes. No user count, adoption figure, customer interview, or impact percentage is claimed.

### 9. Accessibility
The assistant supports Urdu, English, and Pashto response choices; users can upload images/PDFs and edit extracted text. Piper TTS exists in code but is disabled unless configured. The project has no formal accessibility audit in the inspected materials. Do not claim WCAG conformance or full UI localization.

### 10. UI / UX
The left capture shows a fictional notice and its OCR/explanation flow. The right capture shows source search where results are visibly marked as unverified research candidates. The capture contains a programme query and should be presented only as a UI example, not as current scholarship advice. The repository contains no timed usability study or performance benchmark, so no time-saving percentage is stated.

### 11. Potential to scale
The location seed is a PBS 2023 baseline covering Punjab, Sindh, Khyber Pakhtunkhwa, Balochistan, and Islamabad Capital Territory. The checked-in dataset keeps AJK and Gilgit-Baltistan at top-level locations without district/tehsil detail. Treat current administrative coverage as a limitation, not a live boundary service. Background analysis, source refreshes, caching, monitoring, more languages, mobile access, and partnerships are proposed enhancements.

### 12. Six judging criteria and close
The six criterion labels match the headings provided in the user brief: Technical Implementation; Originality; Real-world Usefulness; Accessibility; UI / UX; Potential to Scale. Confirm exact wording with the event rulebook. Close with the project boundary: Dastak explains and guides; the responsible agency decides.

## Capture and evidence notes

- Screenshots were extracted from the checked-in `video-production/raw/*.webm` recordings at 1920 × 1080. The `02-ask-flow` recording explicitly uses `fictional-demo-notice.png`; its interface labels it fictional and identifies Tesseract as fallback OCR.
- The source-search capture labels results as unverified candidates and advises checking manually. Search results are not presented as official verification.
- The current repository includes tests covering assistant/OpenRouter, OCR and storage, research ingestion, opportunities, auth/migrations, profiles, account deletion, and health. The tests were inspected but not run for this deck task.
- Never use a real citizen document, account, phone number, address, or personal upload in a live demonstration. The captured notice is fictional.
"""
    NOTES_OUT.write_text(notes, encoding="utf-8")


def write_asset_readme():
    text = """# Dastak Venturethon presentation assets

The PNGs in this folder are frames extracted from the repository's checked-in local browser recordings in `video-production/raw/` at 1920 × 1080. They are actual application captures, not generated UI mockups.

- `home.png`: home page, no user content.
- `ask_result.png`: OCR and response for the explicitly fictional demo notice; capture shows Tesseract fallback.
- `source_search.png`: source-search screen; candidates are visibly labeled unverified.
- `discover_list.png`: Discover filters and listing interface.
- `discover_detail.png`, `dashboard.png`: additional local capture frames, retained for reference; not used to assert any programme details.
- `ask_capture.png`: OCR text review and fictional notice upload state.
- `build_presentation.py`: generator for the editable PPTX, PDF companion, and speaker notes.

The slides use native PowerPoint text, shapes, labels, and diagrams wherever practical. Product screenshots are the only raster interface evidence. The PDF is selectable text and raster screenshots, generated from the same layout/copy plan.
"""
    (ASSETS / "README.md").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pptx-only", action="store_true")
    parser.add_argument("--pdf-only", action="store_true")
    args = parser.parse_args()
    if not args.pdf_only:
        build_deck()
    if not args.pptx_only:
        render_pdf()
    write_notes()
    write_asset_readme()
    print(json.dumps({"pptx": str(PPTX_OUT), "pdf": str(PDF_OUT), "notes": str(NOTES_OUT), "slides": 12}, indent=2))

