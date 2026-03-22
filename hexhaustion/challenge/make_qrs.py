#!/usr/bin/env python3

import qrcode
from qrcode.constants import ERROR_CORRECT_M


def make_qr(text, output_path):
    qr = qrcode.QRCode(error_correction=ERROR_CORRECT_M)
    qr.add_data(text)
    qr.make(fit=True)
    img = qr.make_image()
    img.save(output_path)


def main():
    for idx in range(1, 5):
        input_path = f"challenge_{idx}.txt"
        output_path = f"flag_{idx}.png"
        with open(input_path, "r", encoding="utf-8") as handle:
            text = handle.read()
        make_qr(text, output_path)


if __name__ == "__main__":
    main()
