#!/usr/bin/env python3

import argparse
import base64
import math
import os
import re
import secrets
import signal
import sys
import time
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


def parse_128bit_hex(value: str, name: str) -> int:
    if value.startswith("0x") or value.startswith("0X"):
        value = value[2:]
    if len(value) != 32:
        raise ValueError(f"{name} must be exactly 32 hex chars (128 bits)")
    try:
        out = int(value, 16)
    except ValueError as exc:
        raise ValueError(f"{name} is not valid hex") from exc
    if out < 0 or out >= (1 << 128):
        raise ValueError(f"{name} must fit in 128 bits")
    return out


def gm_encrypt_bit(bit: int, n: int, x: int) -> int:
    while True:
        y = secrets.randbelow(n - 2) + 2
        if math.gcd(y, n) == 1:
            break
    c = pow(y, 2, n)
    if bit:
        c = (c * x) % n
    return c


def gm_encrypt_128_bits(aes_key: int, n: int, x: int) -> list[int]:
    out = []
    for i in range(128):
        bit = (aes_key >> (127 - i)) & 1
        out.append(gm_encrypt_bit(bit, n, x))
    return out


def aes_cbc_encrypt_nullpad(plaintext: bytes, key: bytes, iv: bytes) -> bytes:
    pad_len = (-len(plaintext)) % 16
    padded = plaintext + (b"\x00" * pad_len)
    cipher = Cipher(algorithms.AES(key), modes.CBC(iv))
    enc = cipher.encryptor()
    return enc.update(padded) + enc.finalize()


def read_key_pub(path: str) -> tuple[int, int]:
    fields = {}
    try:
        with open(path, "r", encoding="ascii") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" not in line:
                    raise ValueError(f"invalid line in public key: {line!r}")
                k, v = line.split("=", 1)
                fields[k.strip()] = v.strip()
    except OSError as err:
        raise ValueError(f"unable to read public key file: {err}") from err

    if "n" not in fields or "x" not in fields:
        raise ValueError("public key file must contain n= and x= fields")
    try:
        n = int(fields["n"], 16)
        x = int(fields["x"], 16)
    except ValueError as err:
        raise ValueError("n and x in public key must be valid hex") from err
    if n <= 0 or x <= 0:
        raise ValueError("n and x must be positive")
    return n, x


def valid_knowledge_desc(s: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9 _.-]{1,64}", s))


def default_desc_from_file(path: str) -> str:
    name = os.path.basename(path)
    cleaned = "".join(ch if re.match(r"[A-Za-z0-9 _.-]", ch) else "_" for ch in name)
    cleaned = cleaned[:64]
    if not cleaned:
        cleaned = "knowledge"
    return cleaned


def wrap_text(s: str, width: int) -> list[str]:
    if width <= 0:
        return [s]
    return [s[i : i + width] for i in range(0, len(s), width)]


def main() -> int:
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)

    parser = argparse.ArgumentParser(
        description="Emit kproof submit-k input transcript to stdout"
    )
    parser.add_argument("--aes-key", help="128-bit AES key (hex); random if omitted")
    parser.add_argument("--iv", help="128-bit IV (hex); random if omitted")
    parser.add_argument("--file", required=True, help="Path to plaintext file")
    parser.add_argument("--key-pub", required=True, help="Path to kproof public key file")
    parser.add_argument("--name", help="Knowledge description (default: filename)")
    args = parser.parse_args()

    try:
        n, x = read_key_pub(args.key_pub)
    except ValueError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1

    try:
        if args.aes_key is not None:
            aes_key_int = parse_128bit_hex(args.aes_key, "aes-key")
        else:
            aes_key_int = int.from_bytes(secrets.token_bytes(16), "big")
            print(f"generated aes-key: {aes_key_int:032x}", file=sys.stderr)

        if args.iv is not None:
            iv_int = parse_128bit_hex(args.iv, "iv")
        else:
            iv_int = int.from_bytes(secrets.token_bytes(16), "big")
            print(f"generated iv: {iv_int:032x}", file=sys.stderr)
    except ValueError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1

    enc_key = gm_encrypt_128_bits(aes_key_int, n, x)
    aes_key_bytes = aes_key_int.to_bytes(16, "big")
    iv_bytes = iv_int.to_bytes(16, "big")

    try:
        file_bytes = open(args.file, "rb").read()
    except OSError as err:
        print(f"error: unable to read file: {err}", file=sys.stderr)
        return 1

    if len(file_bytes) > (1 << 20):
        print("error: file is larger than 1MB", file=sys.stderr)
        return 1

    if args.name is not None:
        knowledge_desc = args.name
        if not valid_knowledge_desc(knowledge_desc):
            print("error: --name must match [a-zA-Z0-9 _.-] and be 1-64 chars", file=sys.stderr)
            return 1
    else:
        knowledge_desc = default_desc_from_file(args.file)

    ciphertext = aes_cbc_encrypt_nullpad(file_bytes, aes_key_bytes, iv_bytes)
    b64 = base64.b64encode(ciphertext).decode("ascii")

    try:
        time.sleep(1.0)
        print("pubkey")
        time.sleep(1.0)
        print("submit-k")
        time.sleep(1.0)
        print(knowledge_desc)
        time.sleep(1.0)
        for c in enc_key:
            print(f"0x{c:x}")
        time.sleep(1.0)
        print(f"{iv_int:032x}")
        time.sleep(1.0)
        print(len(file_bytes))
        time.sleep(1.0)
        for line in wrap_text(b64, 72):
            print(line)
        print("")
        time.sleep(1.0)
    except BrokenPipeError:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
