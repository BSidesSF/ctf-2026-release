#!/usr/bin/env python3

import random
import string
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


WIDTH = 13_000
HEIGHT = 600
ITERATIONS = 25_000
LEFT = 200
BSTEP = 100
WSTEP = 110
FSMIN = 14
FSMAX = 24
#ALPHABET = string.ascii_letters + string.digits
#ALPHABET = '0123456789ABCDEF'
ALPHABET = '01'
FLAG_PATH = Path("flag_bw.png")
OUTPUT_PATH = Path("stereotype.png")


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype("DejaVuSans.ttf", size)
    except OSError:
        return ImageFont.load_default()


def main() -> None:
    flag_img = Image.open(FLAG_PATH).convert("L")
    if flag_img.size != (WIDTH, HEIGHT):
        raise ValueError(
            f"{FLAG_PATH} must be {WIDTH}x{HEIGHT}, got {flag_img.size[0]}x{flag_img.size[1]}"
        )

    canvas = Image.new("RGB", (WIDTH, HEIGHT), "white")
    draw = ImageDraw.Draw(canvas)
    pixels = flag_img.load()

    for _ in range(ITERATIONS):
        char = random.choice(ALPHABET)
        color = (
            random.randint(0, 255),
            random.randint(0, 255),
            random.randint(0, 255),
        )
        font_size = random.randint(FSMIN, FSMAX)
        font = load_font(font_size)
        x = random.randint(0, LEFT)
        y = random.randint(0, HEIGHT - 1)

        draw.text((x, y), char, fill=color, font=font)

        current_x = x
        while True:
            probe_x = current_x + BSTEP
            if probe_x >= WIDTH:
                break

            probe_pixel = pixels[probe_x, y]
            step = BSTEP if probe_pixel < 128 else WSTEP
            next_x = current_x + step

            if next_x >= WIDTH:
                break

            draw.text((next_x, y), char, fill=color, font=font)
            current_x = next_x

    canvas_pixels = canvas.load()
    white = (255, 255, 255)

    for x in range(LEFT + 1, WIDTH):
        for y in range(HEIGHT):
            if canvas_pixels[x, y] != white:
                continue

            step = BSTEP if pixels[x, y] < 128 else WSTEP
            source_x = x - step
            if source_x < 0:
                continue

            canvas_pixels[x, y] = canvas_pixels[source_x, y]

    canvas.save(OUTPUT_PATH)


if __name__ == "__main__":
    main()
