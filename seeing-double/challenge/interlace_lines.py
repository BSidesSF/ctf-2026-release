#!/usr/bin/env python3

import argparse
import sys
from pathlib import Path

from PIL import Image


def build_interlaced_images(path_a: Path, path_b: Path) -> tuple[Image.Image, Image.Image]:
    with Image.open(path_a) as img_a, Image.open(path_b) as img_b:
        if img_a.size != img_b.size:
            raise ValueError(
                f"Input images must have the same dimensions: {img_a.size} != {img_b.size}"
            )

        width, height = img_a.size
        mode = "RGBA"
        a_rgba = img_a.convert(mode)
        b_rgba = img_b.convert(mode)

        ab = Image.new(mode, (width, height))
        ba = Image.new(mode, (width, height))

        for y in range(height):
            # y is 0-indexed: even y = 1st, 3rd, 5th... lines to humans.
            if y % 2 == 0:
                ab.paste(a_rgba.crop((0, y, width, y + 1)), (0, y))
                ba.paste(b_rgba.crop((0, y, width, y + 1)), (0, y))
            else:
                ab.paste(b_rgba.crop((0, y, width, y + 1)), (0, y))
                ba.paste(a_rgba.crop((0, y, width, y + 1)), (0, y))

        return ab, ba


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Interlace two same-sized PNG images into ab.png and ba.png."
    )
    parser.add_argument("image_a", type=Path, help="Path to image A (PNG)")
    parser.add_argument("image_b", type=Path, help="Path to image B (PNG)")
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    try:
        ab_img, ba_img = build_interlaced_images(args.image_a, args.image_b)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    ab_img.save("ab.png")
    ba_img.save("ba.png")
    print("Wrote ab.png and ba.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
