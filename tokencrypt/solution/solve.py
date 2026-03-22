#!/usr/bin/env python3
"""Solve TokenCrypt.ai with a "slide" attack

This script assumes we can get:
1. The encrypted flag tokens at 1024 rounds.
2. Ciphertexts for a known set of 64 probe tokens at 16 rounds.

Why this works:
- TokenCrypt at 1024 rounds is 64 repeated 16-round chunks.
- If we recover the inverse of one 16-round chunk, we can apply it 64 times
  in reverse order to peel the full encryption.
- The chunk counter XOR used by tokencrypt must also be reversed each step.
"""

from __future__ import annotations

import ast
import re
import sys

from recover_round import invert_one_round, recover_round_components


MASK24 = (1 << 24) - 1
MIN_TOKEN_VALUE = 100_000
PROBE_COUNT = 64
PROBE_ROUNDS = 16
FLAG_ROUNDS = 1024
FLAG_CHUNKS = FLAG_ROUNDS // 16
PROBE_TOKENS = [MIN_TOKEN_VALUE + i for i in range(PROBE_COUNT)]

TC_AI_RE = re.compile(r"^\s*tc\.ai\(\s*(\d+)\s*,\s*(\[.*\])\s*\)\s*$", re.IGNORECASE)


def parse_tokens_input(raw: str) -> tuple[int | None, list[int]]:
    """Parse either '[...]' or 'tc.ai(rounds, [...])'.

    We accept both raw lists and wrapped demo output to keep operator workflow
    simple while copying/pasting from tc_demo.
    """
    rounds = None
    payload = raw.strip()
    m = TC_AI_RE.match(payload)
    if m:
        rounds = int(m.group(1))
        payload = m.group(2)
    try:
        value = ast.literal_eval(payload)
    except Exception as exc:
        raise ValueError(f"invalid list input: {exc}") from exc
    if not isinstance(value, list) or not all(isinstance(x, int) for x in value):
        raise ValueError("expected a list of integers")
    if not all(0 <= x <= MASK24 for x in value):
        raise ValueError(f"all values must be in [0, {MASK24}]")
    return rounds, value


def decrypt_token_1024(ct: int, s: int, b24: int, minv_rows: list[int]) -> int:
    """Decrypt one 1024-round token from the recovered one-chunk inverse.

    Encrypt side for each chunk c does:
        state <- F(state XOR c)

    So decrypt must run in reverse chunk order:
        state <- F^-1(state) XOR c
    """
    x = ct & MASK24
    for c in reversed(range(FLAG_CHUNKS)):
        x = invert_one_round(x, s, b24, minv_rows) ^ c
    return x & MASK24


def main() -> int:
    print("TokenCrypt.ai solver")
    print("")
    print("Step 1: Paste encrypted flag tokens from `getflag` output.")
    print("Accepted formats: tc.ai(1024, [...]) or [...]")
    raw_flag = input("encrypted_flag> ")

    print("")
    print("Step 2: Ask tc_demo to encrypt this exact 64-token probe list at 16 rounds:")
    print(PROBE_TOKENS)
    print("Paste result as tc.ai(16, [...]) or [...].")
    raw_probe = input("probe_ciphertexts> ")

    try:
        flag_rounds, enc_flag_tokens = parse_tokens_input(raw_flag)
        probe_rounds, enc_probe_tokens = parse_tokens_input(raw_probe)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if flag_rounds is not None and flag_rounds != FLAG_ROUNDS:
        print(
            f"error: encrypted flag must be from {FLAG_ROUNDS} rounds, got {flag_rounds}",
            file=sys.stderr,
        )
        return 1

    if probe_rounds is not None and probe_rounds != PROBE_ROUNDS:
        print(
            f"error: probe ciphertexts must be from {PROBE_ROUNDS} rounds, got {probe_rounds}",
            file=sys.stderr,
        )
        return 1

    if len(enc_probe_tokens) != PROBE_COUNT:
        print(
            f"error: expected exactly {PROBE_COUNT} probe ciphertexts, got {len(enc_probe_tokens)}",
            file=sys.stderr,
        )
        return 1

    # Build known pairs (x, y) for 16-round encryption oracle data.
    # These are enough for recover_round to brute-force s and solve affine layer.
    pairs = list(zip(PROBE_TOKENS, enc_probe_tokens))
    try:
        s, b24, _m_rows, minv_rows = recover_round_components(pairs)
    except Exception as exc:
        print(f"error: failed to recover one-round inverse: {exc}", file=sys.stderr)
        return 2

    # Once one chunk inverse is known, slide backwards through all 64 chunks.
    recovered = [decrypt_token_1024(ct, s, b24, minv_rows) for ct in enc_flag_tokens]
    print("")
    print("Recovered flag tokens:")
    print(recovered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
