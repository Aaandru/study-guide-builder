"""Draw the app icon (a page with a yellow tick, inside a ring of progress marks) as a multi-resolution Windows .ico.

The same picture is the favicon and the logo in _system/app/index.html. Below 64 pixels the ring would be mush, so the
small sizes leave it out and show the page larger.
"""
import math
from pathlib import Path
from PIL import Image, ImageDraw

BLUE, NAVY, GOLD = (34, 48, 224), (20, 25, 122), (255, 216, 74)
BACK_PAGE, FOLD, LINES, FAINT = (143, 155, 255), (185, 193, 255), (198, 204, 245), (100, 110, 233)
SIZES = (16, 24, 32, 48, 64, 128, 256)


def draw_icon(size: int) -> Image.Image:
    big = size * (8 if size <= 64 else 4)       # drawn larger, then reduced, for smooth edges
    k = big / 1080                              # the picture is designed on 1080 x 1080, with (0, 0) in the middle
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, big - 1, big - 1], radius=240 * k, fill=BLUE)
    ring = size >= 64
    zoom = 1.0 if ring else 1.5

    def at(x, y, turn=0.0, dx=0.0, dy=0.0):
        a = math.radians(turn)
        x, y = x * math.cos(a) - y * math.sin(a) + dx, x * math.sin(a) + y * math.cos(a) + dy
        return ((x * zoom - 10) * k + big / 2, (y * zoom - 14) * k + big / 2)

    def stroke(points, width, fill, *where):
        pts = [at(x, y, *where) for x, y in points]
        r = width * zoom * k / 2
        d.line(pts, fill=fill, width=max(1, round(2 * r)))
        for x, y in pts:
            d.ellipse([x - r, y - r, x + r, y + r], fill=fill)

    def corner(cx, cy, start):                  # a quarter circle of radius 34
        return [(cx + 34 * math.cos(math.radians(start + i * 9)), cy + 34 * math.sin(math.radians(start + i * 9))) for i in range(11)]

    def page(fill, *where):
        outline = corner(-136, -225, 180) + [(78, -259), (190, -147)] + corner(156, 225, 0) + corner(-136, 225, 90)
        d.polygon([at(x, y, *where) for x, y in outline], fill=fill)

    if ring:
        for i in range(28):
            a = math.radians((i + 0.5) * 360 / 28)
            x, y, r = math.sin(a), -math.cos(a), 13 * k
            ends = [(big / 2 + x * q * k, big / 2 + y * q * k) for q in (423, 471)]
            colour = (255, 255, 255) if i < 21 else FAINT
            d.line(ends, fill=colour, width=round(2 * r))
            for ex, ey in ends:
                d.ellipse([ex - r, ey - r, ex + r, ey + r], fill=colour)

    back, front = (-13, -38, 6), (4, -13, -3)
    page(BACK_PAGE, *back)
    page((255, 255, 255), *front)
    d.polygon([at(x, y, *front) for x, y in [(78, -259), (190, -147), (112, -147)] + corner(112, -181, 90)], fill=FOLD)
    stroke([(-88, -148), (4, -148)], 48, NAVY, *front)
    if size >= 32:
        stroke([(-94, -58), (114, -58)], 34, LINES, *front)
        stroke([(-94, 14), (60, 14)], 34, LINES, *front)
    for r, colour in ((150, BLUE), (124, GOLD)):
        x, y = at(142, 158)
        d.ellipse([x - r * zoom * k, y - r * zoom * k, x + r * zoom * k, y + r * zoom * k], fill=colour)
    stroke([(86, 162), (126, 202), (200, 118)], 38 if ring else 44, NAVY)
    return img.resize((size, size), Image.LANCZOS)


def make_icon(out_path: Path) -> Path:
    pictures = [draw_icon(s) for s in SIZES]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pictures[-1].save(out_path, format="ICO", sizes=[(s, s) for s in SIZES], append_images=pictures[:-1])
    return out_path


if __name__ == "__main__":
    dest = Path(__file__).resolve().parent / "app_icon.ico"
    make_icon(dest)
    print(f"Wrote {dest} ({dest.stat().st_size} bytes)")
