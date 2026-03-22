#!/usr/bin/env python3

import sys

ALPHABET = "_ABCDEFGHIJKLMNOPQRSTUVWXYZ"
CHAR_TO_VAL = {ch: i for i, ch in enumerate(ALPHABET)}


def from_base27(text: str) -> int:
    n = 0
    for ch in text:
        if ch not in CHAR_TO_VAL:
            raise ValueError(f"invalid character: {ch!r} (allowed: _A-Z)")
        n = n * 27 + CHAR_TO_VAL[ch]
    return n


def to_base120(n: int) -> list[int]:
    if n == 0:
        return [0]
    out = []
    while n > 0:
        n, r = divmod(n, 120)
        out.append(r)
    return out[::-1]


def to_base27_text(n: int) -> str:
    if n == 0:
        return "_"
    out = []
    while n > 0:
        n, r = divmod(n, 27)
        out.append(ALPHABET[r])
    return "".join(reversed(out))


text = sys.argv[1]
number = from_base27(text)
digits120 = to_base120(number)

for d in digits120:
    print(f"{d} -> {to_base27_text(d)}")
