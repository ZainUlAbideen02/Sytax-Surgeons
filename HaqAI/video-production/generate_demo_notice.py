from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "assets" / "fictional-demo-notice.png"
W, H = 1120, 1440
image = Image.new("RGB", (W, H), "#e9efef")
draw = ImageDraw.Draw(image)
regular = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 42)
bold = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 48)
small = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 30)

# A clearly fictional message screenshot used only as OCR demonstration input.
draw.rounded_rectangle((64, 54, W - 64, H - 54), radius=48, fill="#ffffff", outline="#c5d7d4", width=4)
draw.rounded_rectangle((64, 54, W - 64, 174), radius=48, fill="#102a43")
draw.rectangle((64, 126, W - 64, 174), fill="#102a43")
draw.text((108, 88), "MESSAGES · SAMPLE SCREEN", font=small, fill="#c9e8e2")
draw.text((108, 222), "FICTIONAL DEMO NOTICE", font=bold, fill="#0f766e")
draw.text((108, 286), "Not a real government announcement", font=small, fill="#52606d")
draw.rounded_rectangle((100, 368, W - 100, 1240), radius=34, fill="#f4f7f6", outline="#d9e8e5", width=3)

lines = [
    "This sample message is for a",
    "Dastak demonstration only.",
    "",
    "A learning grant registration",
    "opens on Monday.",
    "",
    "It does not name a government",
    "department, list eligibility",
    "rules, provide an award amount,",
    "or include an official link.",
    "",
    "Always verify announcements",
    "with the issuing organization.",
    "",
    "No real programme. No real deadline.",
]
y = 416
for line in lines:
    draw.text((142, y), line, font=regular, fill="#102a43")
    y += 60 if line else 30

draw.text((108, 1290), "FICTIONAL SAMPLE · FOR PRODUCT DEMONSTRATION ONLY", font=small, fill="#667784")
image.save(OUT, format="PNG", optimize=True)
print(OUT)
