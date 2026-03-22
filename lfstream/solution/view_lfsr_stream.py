#!/usr/bin/env python3
import argparse


def xor_bytes(a: bytes, b: bytes) -> bytes:
    return bytes(x ^ y for x, y in zip(a, b))


def bytes_to_bits(data: bytes) -> str:
    return "".join(f"{b:08b}" for b in data)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Print recovered keystream bits (ciphertext XOR known plaintext) in fixed-width lines"
    )
    parser.add_argument("ciphertext", help="Ciphertext file")
    parser.add_argument("known_plaintext", help="Known plaintext file (usually a known prefix)")
    parser.add_argument("lfsr_len", type=int, help="LFSR width in bits (must be multiple of 8)")
    args = parser.parse_args()

    if args.lfsr_len <= 0 or args.lfsr_len % 8 != 0:
        raise SystemExit("lfsr_len must be a positive multiple of 8")

    with open(args.ciphertext, "rb") as f:
        ctext = f.read()
    with open(args.known_plaintext, "rb") as f:
        known = f.read()

    overlap = min(len(ctext), len(known))
    if overlap == 0:
        raise SystemExit("Need non-empty overlap between ciphertext and known plaintext")

    stream = xor_bytes(ctext[:overlap], known[:overlap])
    bits = bytes_to_bits(stream)

    rows = len(bits) // args.lfsr_len
    prev = None
    for i in range(rows):
        start = i * args.lfsr_len
        end = start + args.lfsr_len
        cur = bits[start:end]
        print(cur)
        if prev is not None:
            # Galois right-shift expectation: next ~= (prev >> 1), then taps may flip bits.
            shifted_prev = "0" + prev[:-1]
            marks = "".join("^" if a != b else " " for a, b in zip(shifted_prev, cur))
            print(marks)
        prev = cur

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
