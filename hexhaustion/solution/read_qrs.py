#!/usr/bin/env python3

from PIL import Image
from pyzbar.pyzbar import decode
import sys


def read_qr(path):
    img = Image.open(path)
    results = decode(img)
    if not results:
        return None
    return results[0].data.decode("utf-8", errors="replace")


def main():
    if len(sys.argv) < 2:
        print(f"Usage: {sys.argv[0]} <image> [<image> ...]")
        raise SystemExit(1)

    for path in sys.argv[1:]:
        text = read_qr(path)
        if text is None:
            print(f"{path}: no QR code found")
        else:
            print(f"{path}:")
            print(text)


if __name__ == "__main__":
    main()
