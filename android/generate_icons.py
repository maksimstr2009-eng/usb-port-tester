from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
SIZES = {
    "mipmap-mdpi": 48,
    "mipmap-hdpi": 72,
    "mipmap-xhdpi": 96,
    "mipmap-xxhdpi": 144,
    "mipmap-xxxhdpi": 192,
}


def make_icon(size: int) -> Image.Image:
    # Draw at 4x for crisp antialiasing
    scale = 4
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Rounded dark navy background
    pad = int(s * 0.04)
    r = int(s * 0.22)
    d.rounded_rectangle([pad, pad, s - pad, s - pad], radius=r, fill=(15, 23, 42, 255), outline=(56, 189, 248, 255), width=max(2, s // 32))

    # Stylized USB trident symbol in cyan + green status dot
    cx = s // 2
    lw = max(3, int(s * 0.075))
    cyan = (56, 189, 248, 255)
    green = (34, 197, 94, 255)

    # Main vertical stem
    d.line([(cx, int(s * 0.76)), (cx, int(s * 0.24))], fill=cyan, width=lw)
    # Bottom circle
    br = int(s * 0.095)
    d.ellipse([cx - br, int(s * 0.76) - br, cx + br, int(s * 0.76) + br], fill=cyan)
    # Top triangle arrow
    d.polygon([
        (cx, int(s * 0.14)),
        (cx - int(s * 0.11), int(s * 0.29)),
        (cx + int(s * 0.11), int(s * 0.29)),
    ], fill=cyan)

    # Left branch (circle node)
    d.line([(cx, int(s * 0.58)), (int(s * 0.30), int(s * 0.44)), (int(s * 0.30), int(s * 0.34))], fill=cyan, width=int(lw * 0.85))
    lr = int(s * 0.068)
    d.ellipse([int(s * 0.30) - lr, int(s * 0.31) - lr, int(s * 0.30) + lr, int(s * 0.31) + lr], fill=green)

    # Right branch (square node)
    d.line([(cx, int(s * 0.52)), (int(s * 0.70), int(s * 0.39)), (int(s * 0.70), int(s * 0.31))], fill=cyan, width=int(lw * 0.85))
    sr = int(s * 0.062)
    d.rectangle([int(s * 0.70) - sr, int(s * 0.28) - sr, int(s * 0.70) + sr, int(s * 0.28) + sr], fill=cyan)

    return img.resize((size, size), Image.Resampling.LANCZOS)


def main():
    for folder, size in SIZES.items():
        out_dir = ROOT / "res" / folder
        out_dir.mkdir(parents=True, exist_ok=True)
        make_icon(size).save(out_dir / "ic_launcher.png")
    print("Generated launcher icons.")


if __name__ == "__main__":
    main()
