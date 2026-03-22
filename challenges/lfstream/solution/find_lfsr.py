#!/usr/bin/env python3
"""Recover likely Galois LFSR length/mask from ciphertext + known plaintext prefix.

Assumed LFSR model:
    out = state & 1
    state >>= 1
    if out:
        state ^= TAP_MASK
"""

import argparse
from dataclasses import dataclass

# Hardcoded search defaults.
SEARCH_MIN_BITS = 8
SEARCH_MAX_BITS = 64
SEARCH_STEP_BITS = 8  # Assume byte-aligned LFSR sizes.


def xor_bytes(a: bytes, b: bytes) -> bytes:
    return bytes(x ^ y for x, y in zip(a, b))


def bytes_to_bits(data: bytes) -> str:
    return "".join(f"{b:08b}" for b in data)


def states_from_bits(bits: str, n: int) -> list[int]:
    count = len(bits) // n
    return [int(bits[i * n : (i + 1) * n], 2) for i in range(count)]


def mask_to_taps(mask: int, n: int) -> tuple[int, ...]:
    return tuple(bit for bit in range(n - 1, -1, -1) if (mask >> bit) & 1)


@dataclass
class Candidate:
    n: int
    transitions: int
    lsb_one: int
    lsb_zero: int
    mismatch: int
    mismatch_rate: float
    best_mask: int | None
    best_mask_support: int


def analyze_candidate(states: list[int], n: int) -> Candidate:
    transitions = max(0, len(states) - 1)
    if transitions == 0:
        return Candidate(
            n=n,
            transitions=0,
            lsb_one=0,
            lsb_zero=0,
            mismatch=0,
            mismatch_rate=1.0,
            best_mask=None,
            best_mask_support=0,
        )

    mask_counts: dict[int, int] = {}
    lsb_one = 0
    lsb_zero = 0
    zero_mismatch = 0

    for i in range(transitions):
        s = states[i]
        nxt = states[i + 1]
        base = s >> 1
        if s & 1:
            lsb_one += 1
            derived_mask = base ^ nxt
            mask_counts[derived_mask] = mask_counts.get(derived_mask, 0) + 1
        else:
            lsb_zero += 1
            if nxt != base:
                zero_mismatch += 1

    best_mask = None
    best_mask_support = 0
    if mask_counts:
        best_mask, best_mask_support = max(mask_counts.items(), key=lambda kv: kv[1])

    if best_mask is None:
        mismatch = zero_mismatch + lsb_one
    else:
        mismatch = 0
        for i in range(transitions):
            s = states[i]
            nxt = states[i + 1]
            expected = (s >> 1) ^ (best_mask if (s & 1) else 0)
            if expected != nxt:
                mismatch += 1

    mismatch_rate = mismatch / transitions
    return Candidate(
        n=n,
        transitions=transitions,
        lsb_one=lsb_one,
        lsb_zero=lsb_zero,
        mismatch=mismatch,
        mismatch_rate=mismatch_rate,
        best_mask=best_mask,
        best_mask_support=best_mask_support,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Find likely Galois LFSR length and TAP_MASK")
    parser.add_argument("ciphertext", help="Ciphertext file")
    parser.add_argument("known_plaintext", help="Known plaintext prefix file")
    parser.add_argument("--min-len", type=int, default=SEARCH_MIN_BITS, help="Minimum candidate LFSR length")
    parser.add_argument("--max-len", type=int, default=SEARCH_MAX_BITS, help="Maximum candidate LFSR length")
    parser.add_argument("--step", type=int, default=SEARCH_STEP_BITS, help="LFSR length step size")
    parser.add_argument("--top", type=int, default=10, help="How many best lengths to print")
    args = parser.parse_args()

    if args.min_len < 2 or args.max_len < args.min_len or args.step <= 0:
        raise SystemExit("Invalid candidate length range")

    with open(args.ciphertext, "rb") as f:
        ctext = f.read()
    with open(args.known_plaintext, "rb") as f:
        known = f.read()

    known_span = min(len(ctext), len(known))
    if known_span == 0:
        raise SystemExit("Need non-empty overlap between ciphertext and known plaintext")

    recovered_keystream = xor_bytes(ctext[:known_span], known[:known_span])
    bits = bytes_to_bits(recovered_keystream)

    print(f"Recovered keystream bytes: {known_span}")
    print(f"Recovered keystream bits:  {len(bits)}")

    candidates: list[Candidate] = []
    for n in range(args.min_len, args.max_len + 1, args.step):
        states = states_from_bits(bits, n)
        c = analyze_candidate(states, n)
        if c.transitions > 0:
            candidates.append(c)

    candidates.sort(
        key=lambda c: (
            c.mismatch_rate,
            c.mismatch,
            -(c.best_mask_support / c.lsb_one) if c.lsb_one else -1.0,
            c.n,
        )
    )

    print("\nBest length candidates (lower is better):")
    print("len mismatch lsb1 mask_support tap_mask taps")
    for c in candidates[: args.top]:
        mm = f"{c.mismatch}/{c.transitions}={c.mismatch_rate:.6f}"
        if c.best_mask is not None:
            support = f"{c.best_mask_support}/{c.lsb_one}" if c.lsb_one else "-"
            mask_hex = f"0x{c.best_mask:0{c.n // 4}x}"
            taps = str(mask_to_taps(c.best_mask, c.n))
        else:
            support = "0/0"
            mask_hex = "-"
            taps = "-"
        print(f"{c.n:>3} {mm:<20} {c.lsb_one:>4} {support:>11} {mask_hex:>10} {taps}")

    best = candidates[0] if candidates else None
    if best and best.lsb_one < 2:
        print("\nNote: too few LSB=1 transitions to confidently infer TAP_MASK.")
        print("Use more known plaintext bytes.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
