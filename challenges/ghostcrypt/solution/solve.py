#!/usr/bin/env python3
import argparse
import itertools
import re
from typing import Dict, Iterable, List, Set, Tuple

GRID_SIZE = 5
ALPHABET_25 = "ABCDEFGHJKLMNOPQRSTUVWXYZ"
BASE_GRID = [
    ["A", "B", "C", "D", "E"],
    ["F", "G", "H", "J", "K"],
    ["L", "M", "N", "O", "P"],
    ["Q", "R", "S", "T", "U"],
    ["V", "W", "X", "Y", "Z"],
]

def normalize_ciphertext(value: str) -> str:
    value = value.upper().replace("I", "J")
    return re.sub(r"[^A-Z ]", "", value)


def load_wordlist(path: str) -> Set[str]:
    words: Set[str] = set()
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            word = line.strip().upper()
            if not word:
                continue
            word = word.replace("I", "J")
            words.add(word)
    # Common single-letter words are valid in plaintext even if missing from list.
    words.update({"A", "J"})
    return words


def grid_signature(grid: List[List[str]]) -> Tuple[str, ...]:
    return tuple(grid[row][col] for row in range(GRID_SIZE) for col in range(GRID_SIZE))


def iter_grid_permutations() -> Iterable[Tuple[str, ...]]:
    row_permutations = itertools.permutations(range(GRID_SIZE))
    col_permutations = list(itertools.permutations(range(GRID_SIZE)))
    for row_perm in row_permutations:
        for col_perm in col_permutations:
            grid = [
                [BASE_GRID[row_perm[row]][col_perm[col]] for col in range(GRID_SIZE)]
                for row in range(GRID_SIZE)
            ]
            yield grid_signature(grid)


def decrypt_with_signature(signature: Tuple[str, ...], ciphertext: str) -> str:
    # Encryption maps base -> permuted. Decryption uses inverse: permuted -> base.
    inverse_substitution: Dict[str, str] = {}
    idx = 0
    for row in range(GRID_SIZE):
        for col in range(GRID_SIZE):
            permuted_letter = signature[idx]
            base_letter = BASE_GRID[row][col]
            inverse_substitution[permuted_letter] = base_letter
            idx += 1

    output_chars: List[str] = []
    for ch in ciphertext:
        if ch == " ":
            output_chars.append(" ")
        else:
            output_chars.append(inverse_substitution[ch])
    return "".join(output_chars)


def candidate_is_dictionary_plaintext(candidate: str, wordlist: Set[str]) -> bool:
    words = [w for w in candidate.split(" ") if w]
    if not words:
        return False
    return all(word in wordlist for word in words)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Brute force GhostCrypt ciphertext by enumerating all recursive row/column "
            "swap permutations (10 swap steps total)."
        )
    )
    parser.add_argument("ciphertext", nargs="?", help="Ciphertext with spaces.")
    parser.add_argument(
        "--wordlist",
        default="words.txt",
        help="Path to word list file (default: words.txt).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    raw_ciphertext = args.ciphertext if args.ciphertext is not None else input("Ciphertext: ")
    ciphertext = normalize_ciphertext(raw_ciphertext)
    if not ciphertext:
        print("No usable ciphertext after normalization.")
        return 1

    wordlist = load_wordlist(args.wordlist)
    printed = set()
    for signature in iter_grid_permutations():
        candidate = decrypt_with_signature(signature, ciphertext)
        if candidate in printed:
            continue
        if candidate_is_dictionary_plaintext(candidate, wordlist):
            print(candidate)
            printed.add(candidate)

    if not printed:
        print("No candidates found.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
