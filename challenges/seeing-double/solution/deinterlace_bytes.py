#!/usr/bin/env python3

import argparse
from pathlib import Path


def deinterlace_bytes(data: bytes) -> tuple[bytes, bytes]:
    file_a = data[0::2]
    file_b = data[1::2]
    return file_a, file_b


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Split an interlaced byte file into two output files."
    )
    parser.add_argument("combo", type=Path, help="Combined interlaced input file")
    parser.add_argument("a", type=Path, help="Output path for file A (even bytes)")
    parser.add_argument("b", type=Path, help="Output path for file B (odd bytes)")
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    combo_data = args.combo.read_bytes()
    data_a, data_b = deinterlace_bytes(combo_data)

    args.a.write_bytes(data_a)
    args.b.write_bytes(data_b)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
