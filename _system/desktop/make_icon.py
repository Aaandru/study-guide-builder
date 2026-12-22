"""Generate a crisp multi-resolution Windows .ico for Study Hub."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


def make_icon(out_path: Path) -> Path:
    size = 512
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Rounded square base with diagonal navy-to-teal gradient
    mask = Image.new("L", (size, size), 0)
    mdraw = ImageDraw.Draw(mask)
    pad = 24
    mdraw.rounded_rectangle([pad, pad, size - pad, size - pad], radius=108, fill=255)

    grad = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gpx = grad.load()
    c1 = (15, 23, 42)     # #0f172a deep navy
    c2 = (15, 118, 110)   # #0f766e teal
    for y in range(size):
        for x in range(size):
            t = min(1.0, max(0.0, (x * 0.45 + y * 0.55) / size))
            r = int(c1[0] + (c2[0] - c1[0]) * t)
            g = int(c1[1] + (c2[1] - c1[1]) * t)
            b = int(c1[2] + (c2[2] - c1[2]) * t)
            gpx[x, y] = (r, g, b, 255)

    img.paste(grad, (0, 0), mask)

    # Subtle inner border highlight
    draw.rounded_rectangle(
        [pad + 10, pad + 10, size - pad - 10, size - pad - 10],
        radius=98,
        outline=(255, 255, 255, 55),
        width=6,
    )

    # Accent teal-mint underline bar
    bar_y = 374
    draw.rounded_rectangle([144, bar_y, size - 144, bar_y + 18], radius=9, fill=(45, 212, 191, 240))

    # Crisp geometric "SG" monogram
    font = None
    for candidate in (
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\calibrib.ttf",
    ):
        p = Path(candidate)
        if p.exists():
            try:
                font = ImageFont.truetype(str(p), 218)
                break
            except Exception:
                pass
    if font is None:
        font = ImageFont.load_default()

    text = "SG"
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = (size - tw) / 2 - bbox[0]
    ty = 232 - th / 2 - bbox[1]
    draw.text((tx, ty + 4), text, font=font, fill=(0, 0, 0, 90))
    draw.text((tx, ty), text, font=font, fill=(248, 250, 252, 255))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sizes = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    img.save(out_path, format="ICO", sizes=sizes)
    return out_path


if __name__ == "__main__":
    dest = Path(__file__).resolve().parent / "app_icon.ico"
    make_icon(dest)
    print(f"Wrote {dest} ({dest.stat().st_size} bytes)")
