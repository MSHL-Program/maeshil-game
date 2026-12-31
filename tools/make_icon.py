"""Draws icon.ico and assets/mark.png: the MSHL green plum as a game pad. Needs Pillow."""

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
PLUM, SHADE = (134, 196, 107, 255), (98, 160, 78, 255)
LEAF, STEM = (64, 128, 60, 255), (110, 80, 50, 255)
DARK, BG = (16, 22, 18, 255), (22, 26, 31, 255)


def draw(size: int, bg: bool = True) -> Image.Image:
    s = size * 4
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if bg:
        d.rounded_rectangle((0, 0, s - 1, s - 1), radius=s * 0.22, fill=BG)
    d.ellipse((s * 0.12, s * 0.24, s * 0.88, s * 0.92), fill=SHADE)
    d.ellipse((s * 0.17, s * 0.24, s * 0.88, s * 0.92), fill=PLUM)
    d.line((s * 0.50, s * 0.28, s * 0.53, s * 0.12), fill=STEM, width=max(2, int(s * 0.035)))
    d.ellipse((s * 0.54, s * 0.07, s * 0.80, s * 0.20), fill=LEAF)
    # d-pad
    cx, cy, a, b = s * 0.36, s * 0.58, s * 0.125, s * 0.043
    d.rounded_rectangle((cx - a, cy - b, cx + a, cy + b), radius=s * 0.015, fill=DARK)
    d.rounded_rectangle((cx - b, cy - a, cx + b, cy + a), radius=s * 0.015, fill=DARK)
    # buttons
    for x, y in ((0.605, 0.635), (0.725, 0.525)):
        r = s * 0.056
        d.ellipse((s * x - r, s * y - r, s * x + r, s * y + r), fill=DARK)
    return im.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    (ROOT / "assets").mkdir(exist_ok=True)
    draw(256).save(ROOT / "icon.ico", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
    draw(256, bg=False).save(ROOT / "assets" / "mark.png")
    print("icon.ico, assets/mark.png")
