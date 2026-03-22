#!/usr/bin/env python3
"""TokenCrypt.ai demo REPL."""

from __future__ import annotations

import ast
from pathlib import Path

import tokencrypt


SECURITY_LEVELS = {
    "fastest": ("Fastest", 16),
    "default": ("Default", 256),
    "paranoid": ("Paranoid", 1024),
}

MIN_TOKEN_VALUE = 100_000
DEMO_TOKEN_BUDGET = 1000
EXAMPLE_TOKENS = [MIN_TOKEN_VALUE + 1, MIN_TOKEN_VALUE + 2, MIN_TOKEN_VALUE + 3]
EXAMPLE_TOKENS_STR = f"[{EXAMPLE_TOKENS[0]}, {EXAMPLE_TOKENS[1]}, {EXAMPLE_TOKENS[2]}]"

BASE_DIR = Path(__file__).resolve().parent


def parse_tokens(raw: str) -> list[int]:
    try:
        value = ast.literal_eval(raw)
    except Exception as exc:
        raise ValueError(f"invalid token list: {exc}") from exc

    if not isinstance(value, list):
        raise ValueError(f"input must be a list, e.g. {EXAMPLE_TOKENS_STR}")
    if not all(isinstance(x, int) for x in value):
        raise ValueError("all token values must be integers")
    if not all(0 <= x <= tokencrypt.MASK24 for x in value):
        raise ValueError(f"token values must be in [0, {tokencrypt.MASK24}]")
    return value


def parse_user_tokens(raw: str) -> list[int]:
    tokens = parse_tokens(raw)
    if any(x < MIN_TOKEN_VALUE for x in tokens):
        raise ValueError(
            f"sorry, minimum token value for the demo tool is {MIN_TOKEN_VALUE}"
        )
    return tokens


def encrypt_tokens(tokens: list[int], rounds: int) -> list[int]:
    return [tokencrypt.encrypt(tok, rounds=rounds) for tok in tokens]


def print_help() -> None:
    print("TokenCrypt.ai provides purpose-built token encryption for the AI era.")
    print("Per-token encryption avoids packing overhead while keeping throughput high.")
    print("")
    print("Commands:")
    print("  help")
    print("    Show this help message.")
    print("  getflag")
    print("    Show the encrypted challenge flag as tc.ai(1024, [...]).")
    print("  setsecurity")
    print("    Choose Fastest (16), Default (256), or Paranoid (1024) rounds.")
    print("  encrypt")
    print(f"    Enter tokens like {EXAMPLE_TOKENS_STR} and get tc.ai(seclvl, [...]).")
    print(f"    Demo minimum token value is {MIN_TOKEN_VALUE}.")
    print(f"    Demo token budget is {DEMO_TOKEN_BUDGET} total tokens.")
    print("    A full license will of course unlock arbitrary token values.")
    print("  exit / quit")
    print("    Leave the REPL.")


def choose_security(current_key: str) -> str:
    labels = ", ".join(v[0] for v in SECURITY_LEVELS.values())
    raw = input(f"Security level ({labels}) [{SECURITY_LEVELS[current_key][0]}]: ").strip()
    if raw == "":
        return current_key
    key = raw.lower()
    if key not in SECURITY_LEVELS:
        print("error: choose Fastest, Default, or Paranoid")
        return current_key
    return key


def main() -> int:
    tokencrypt.key()
    tokencrypt.test()

    flag_tokens_path = BASE_DIR / "flag_tokens.txt"
    banner_path = BASE_DIR / "banner.txt"

    flag_tokens = parse_tokens(flag_tokens_path.read_text(encoding="utf-8").strip())
    encrypted_flag = encrypt_tokens(flag_tokens, rounds=1024)

    if banner_path.exists():
        banner = banner_path.read_text(encoding="utf-8")
        if banner:
            print(banner, end="" if banner.endswith("\n") else "\n")

    security_key = "default"
    remaining_budget = DEMO_TOKEN_BUDGET

    print("")
    print("Welcome to the TokenCrypt.AI demo tool!")
    print("")
    print("We're excited to share with you our state-of-the-art LLM token encryption.")
    print("While our revolutionary patented military-grade trade secret encryption technology")
    print("is optimized for GPT 5.x tokens, it will work on any LLM tokens.")
    print("")
    print("<secure 96-bit key generated for this session>")
    print("Type 'help' to get started.")

    while True:
        try:
            cmdline = input("\ntc.ai> ").strip()
        except EOFError:
            print("")
            return 0
        except KeyboardInterrupt:
            print("")
            return 0

        if cmdline == "":
            continue

        parts = cmdline.split(maxsplit=1)
        command = parts[0].lower()

        if command in {"quit", "exit"}:
            return 0

        if command == "help":
            print_help()
            continue

        if command == "getflag":
            print(f"tc.ai(1024, {encrypted_flag})")
            continue

        if command == "setsecurity":
            candidate = parts[1].strip().lower() if len(parts) > 1 else None
            if candidate:
                if candidate in SECURITY_LEVELS:
                    security_key = candidate
                else:
                    print("error: choose Fastest, Default, or Paranoid")
                    continue
            else:
                security_key = choose_security(security_key)
            name, rounds = SECURITY_LEVELS[security_key]
            print(f"security set to {name} ({rounds} rounds)")
            continue

        if command == "encrypt":
            if remaining_budget <= 0:
                print("error: demo token budget exhausted. encryption is no longer available.")
                continue
            raw = input("tokens> ")
            try:
                tokens = parse_user_tokens(raw)
            except ValueError as exc:
                print(f"error: {exc}")
                continue
            if len(tokens) > remaining_budget:
                print(
                    f"error: demo token budget exceeded ({remaining_budget} tokens remaining)."
                )
                continue
            _, rounds = SECURITY_LEVELS[security_key]
            ct = encrypt_tokens(tokens, rounds=rounds)
            remaining_budget -= len(tokens)
            budget_pct = (remaining_budget / DEMO_TOKEN_BUDGET) * 100.0
            print(f"tc.ai({rounds}, {ct})")
            print(f"demo token budget: {budget_pct:.1f}%")
            continue

        if command == "decrypt":
            print("error: decrypt is not available")
            continue

        print("error: unknown command. type 'help' for available commands.")


if __name__ == "__main__":
    raise SystemExit(main())
