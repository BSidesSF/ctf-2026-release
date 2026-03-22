#!/usr/bin/env python3

import argparse
from pathlib import Path


def interlace_bytes(data1: bytes, data2: bytes) -> bytes:
    max_len = max(len(data1), len(data2))
    padded1 = data1.ljust(max_len, b"\x00")
    padded2 = data2.ljust(max_len, b"\x00")

    out = bytearray(max_len * 2)
    out[0::2] = padded1
    out[1::2] = padded2
    return bytes(out)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Interlace two files by bytes into one output file."
    )
    parser.add_argument("file1", type=Path, help="First input file (goes to even bytes)")
    parser.add_argument("file2", type=Path, help="Second input file (goes to odd bytes)")
    parser.add_argument("output", type=Path, help="Output combined file")
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    data1 = args.file1.read_bytes()
    data2 = args.file2.read_bytes()
    combined = interlace_bytes(data1, data2)
    args.output.write_bytes(combined)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
