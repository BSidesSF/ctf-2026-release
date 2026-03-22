#!/usr/bin/env python3
import argparse

# Hardcoded Galois LFSR parameters.
LFSR_BITS = 32  # Must be a multiple of 8.
SEED = 0x074188A5
# Right-shift Galois mask: if outgoing LSB is 1 after shift, state ^= TAP_MASK.
TAP_MASK = 0x82800010
DEBUG_STATES = 8

if LFSR_BITS % 8 != 0:
    raise SystemExit("LFSR_BITS must be a multiple of 8")

MASK = (1 << LFSR_BITS) - 1
BLOCK_BYTES = LFSR_BITS // 8


def lfsr_step(state: int) -> int:
    out_bit = state & 1
    state >>= 1
    if out_bit:
        state ^= TAP_MASK
    return state & MASK


def stream_words(count: int, seed: int = SEED):
    state = seed & MASK
    for _ in range(count):
        yield state
        state = lfsr_step(state)


def xor_encrypt(infile: str, outfile: str, seed: int = SEED):
    state = seed & MASK

    with open(infile, "rb") as src, open(outfile, "wb") as dst:
        while True:
            chunk = src.read(BLOCK_BYTES)
            if not chunk:
                break

            key = state.to_bytes(BLOCK_BYTES, byteorder="big")
            xored = bytes(b ^ k for b, k in zip(chunk, key))
            dst.write(xored)
            state = lfsr_step(state)


def main():
    parser = argparse.ArgumentParser(
        description=f"Encrypt/decrypt with a simple {LFSR_BITS}-bit Galois LFSR stream"
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help=f"Print first {DEBUG_STATES} LFSR states in {LFSR_BITS}-bit binary",
    )
    parser.add_argument("input_file", help="Path to input file")
    parser.add_argument("output_file", help="Path to output file")
    args = parser.parse_args()

    if args.debug:
        for word in stream_words(DEBUG_STATES):
            print(f"{word:0{LFSR_BITS}b}")

    xor_encrypt(args.input_file, args.output_file)


if __name__ == "__main__":
    main()
