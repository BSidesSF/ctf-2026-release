#!/usr/bin/env python3
import sys
import random

MASK = (1 << 128) - 1

A1 = 265645175144390835861687139373879547149
B1 = 227089509006669178826418507523886751104
A2 = 213199618262696451636191318471217650449
B2 = 268992508776097813590527519319322194462
A3 = 230500464557966844776053247791604388771
B3 = 332500873482335697609919624378413099383
A4 = 141092743552957380792894410589289843053
B4 = 168990646213466405964429500161933890058

INV_A1 = pow(A1, -1, 1 << 128)
INV_A2 = pow(A2, -1, 1 << 128)
INV_A3 = pow(A3, -1, 1 << 128)
INV_A4 = pow(A4, -1, 1 << 128)


def u128_from_bytes_be(b: bytes) -> int:
    return int.from_bytes(b, "big", signed=False)


def u128_to_bytes_be(v: int) -> bytes:
    return int(v & MASK).to_bytes(16, "big", signed=False)


def rng_next(x: int) -> int:
    x &= MASK

    x = (x << 7) ^ x
    x = (x * A1 + B1) & MASK

    x = (x >> 13) ^ x
    x = (x * A2 + B2) & MASK

    x = (x << 19) ^ x
    x = (x * A3 + B3) & MASK

    x = (x >> 23) ^ x
    x = (x * A4 + B4) & MASK

    return x & MASK


def unxorshift_left(y: int, shift: int) -> int:
    # Invert xorshift-left: y = x ^ (x << shift) over 128-bit words.
    # The lowest 'shift' bits of x are unchanged in y, so they are correct.
    # Once those bits are known, they can be shifted up and XOR'd out to
    # recover the next block of bits. Repeating with doubling shift sizes
    # (shift, 2*shift, 4*shift, ...) propagates correctness upward until
    # all 128 bits are reconstructed.
    x = y & MASK
    i = shift
    while i < 128:
        x ^= (x << i) & MASK
        i <<= 1
    return x & MASK


def unxorshift_right(y: int, shift: int) -> int:
    # Invert xorshift-right: y = x ^ (x >> shift) over 128-bit words.
    # This is the same logic as unxorshift_left, but the upper 'shift' bits
    # of x are unchanged in y, so they are correct first. We then propagate
    # correctness downward by XORing shifted versions with doubling offsets.
    x = y & MASK
    i = shift
    while i < 128:
        x ^= (x >> i)
        i <<= 1
    return x & MASK


def rng_prev(x: int) -> int:
    # Reverse rng_next() by undoing each round in reverse order.
    # Each round is: x ^= (x << k) or x ^= (x >> k), then x = x * A + B (mod 2^128).
    # To invert: subtract B (mod 2^128), multiply by A^{-1} (mod 2^128),
    # then apply the appropriate unxorshift_* to undo the xorshift step.
    #
    # A^{-1} is the modular multiplicative inverse of A modulo 2^128: it is the
    # unique value such that (A * A^{-1}) mod 2^128 == 1. Multiplying by A^{-1}
    # is the same as dividing by A in this finite arithmetic. This works because
    # the constants A are odd, so they have inverses modulo 2^128.
    x &= MASK

    x = (x - B4) & MASK
    x = (x * INV_A4) & MASK
    x = unxorshift_right(x, 23)

    x = (x - B3) & MASK
    x = (x * INV_A3) & MASK
    x = unxorshift_left(x, 19)

    x = (x - B2) & MASK
    x = (x * INV_A2) & MASK
    x = unxorshift_right(x, 13)

    x = (x - B1) & MASK
    x = (x * INV_A1) & MASK
    x = unxorshift_left(x, 7)

    return x & MASK


def self_test() -> bool:
    x = random.getrandbits(128)
    y = rng_next(x)
    z = rng_prev(y)
    ok = (x & MASK) == (z & MASK)
    if ok:
        print("self_test: ok")
    else:
        print("self_test: failed")
    return ok


def main() -> int:
    if not self_test():
        return 1

    if len(sys.argv) < 2 or len(sys.argv) > 3:
        print(f"usage: {sys.argv[0]} encfile [outfile]", file=sys.stderr)
        return 1

    in_path = sys.argv[1]
    out_path = sys.argv[2] if len(sys.argv) == 3 else "out.bin"

    with open(in_path, "rb") as f:
        data = f.read()

    if len(data) < 32 or (len(data) % 16) != 0:
        print("input size must be at least 32 bytes and a multiple of 16", file=sys.stderr)
        return 1

    blocks = len(data) // 16

    raw_state = u128_from_bytes_be(data[-32:-16])
    len_state = rng_next(raw_state)
    enc_len = u128_from_bytes_be(data[-16:])
    file_len = enc_len ^ len_state

    content_blocks = blocks - 2
    max_len = content_blocks * 16
    if file_len > max_len:
        print("length block exceeds available data", file=sys.stderr)
        return 1

    out = bytearray(max_len)
    state = raw_state
    for i in range(content_blocks - 1, -1, -1):
        state = rng_prev(state)
        enc_block = u128_from_bytes_be(data[i * 16:(i + 1) * 16])
        plain_block = enc_block ^ state
        out[i * 16:(i + 1) * 16] = u128_to_bytes_be(plain_block)

    with open(out_path, "wb") as f:
        f.write(out[:file_len])

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
