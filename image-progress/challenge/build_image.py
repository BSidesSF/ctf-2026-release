#!/usr/bin/env python3
import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def load_font(size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        "DejaVuSansMono.ttf",
        "DejaVuSans.ttf",
        "LiberationMono-Regular.ttf",
        "Arial.ttf",
    ]
    for name in candidates:
        try:
            return ImageFont.truetype(name, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build a 4096x4096 image with 256x256 ASCII regions."
    )
    parser.add_argument(
        "-o",
        "--output",
        default="ascii_grid.png",
        help="Output image path (default: ascii_grid.png)",
    )
    args = parser.parse_args()

    width = height = 4096
    region = 256
    cols = rows = width // region

    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)

    font_size = 200
    font = load_font(font_size)

    for idx in range(cols * rows):
        ch = chr(idx)
        if not (0x20 <= idx <= 0x7E):
            continue
        gx = idx % cols
        gy = idx // cols
        x0 = gx * region
        y0 = gy * region
        bbox = draw.textbbox((0, 0), ch, font=font)
        text_w = bbox[2] - bbox[0]
        text_h = bbox[3] - bbox[1]
        x = x0 + (region - text_w) // 2 - bbox[0]
        y = y0 + (region - text_h) // 2 - bbox[1]
        draw.text((x, y), ch, fill="black", font=font)

    output_path = Path(args.output)
    img.save(output_path)


if __name__ == "__main__":
    main()
