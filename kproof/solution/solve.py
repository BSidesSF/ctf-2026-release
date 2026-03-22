#!/usr/bin/env python3

import argparse
import base64
import hashlib
import re
import socket
from dataclasses import dataclass

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


PROBE_IV_HEX = "00112233445566778899aabbccddeeff"
PROBE_CT_HEX = "ffeeddccbbaa99887766554433221100"
PROBE_DESC = "oracle-probe"


@dataclass
class transcript_data:
    gm_bits: list[str]
    iv: bytes
    pt_len: int
    ciphertext: bytes


def aes_cbc_decrypt(ciphertext: bytes, key: bytes, iv: bytes) -> bytes:
    dec = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    return dec.update(ciphertext) + dec.finalize()


def parse_transcript(path: str) -> transcript_data:
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        raw_lines = [ln.rstrip("\r\n") for ln in f]

    try:
        i = raw_lines.index("submit-k")
    except ValueError as exc:
        raise ValueError("transcript missing submit-k command") from exc

    if len(raw_lines) < i + 132:
        raise ValueError("transcript too short for submit-k payload")

    gm_lines = raw_lines[i + 2 : i + 2 + 128]
    if len(gm_lines) != 128:
        raise ValueError("transcript missing GM ciphertext lines")
    for n, line in enumerate(gm_lines):
        if not line.startswith("0x"):
            raise ValueError(f"GM line {n} is not 0x-hex")
        int(line[2:], 16)

    iv_line = raw_lines[i + 130].strip()
    if iv_line.startswith("0x"):
        iv_line = iv_line[2:]
    if len(iv_line) != 32:
        raise ValueError("transcript IV is not 128-bit hex")
    iv = bytes.fromhex(iv_line)

    pt_len = int(raw_lines[i + 131].strip())
    if pt_len < 0:
        raise ValueError("negative plaintext length in transcript")

    b64_lines = []
    for line in raw_lines[i + 132 :]:
        s = line.strip()
        if s == "":
            break
        if not re.fullmatch(r"[A-Za-z0-9+/=]+", s):
            break
        b64_lines.append(s)
    if not b64_lines:
        raise ValueError("transcript has no base64 ciphertext lines")
    ciphertext = base64.b64decode("".join(b64_lines), validate=True)

    return transcript_data(gm_bits=gm_lines, iv=iv, pt_len=pt_len, ciphertext=ciphertext)


class kproof_oracle:
    def __init__(self, host: str, port: int, timeout: float):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.probe_iv = bytes.fromhex(PROBE_IV_HEX)
        self.probe_ct = bytes.fromhex(PROBE_CT_HEX)
        self.probe_b64 = base64.b64encode(self.probe_ct).decode("ascii")

        pt0 = aes_cbc_decrypt(self.probe_ct, b"\x00" * 16, self.probe_iv)
        pt1 = aes_cbc_decrypt(self.probe_ct, b"\xff" * 16, self.probe_iv)
        self.sha0 = hashlib.sha256(pt0).hexdigest()
        self.sha1 = hashlib.sha256(pt1).hexdigest()

    def _recv_all(self, sock: socket.socket) -> str:
        out = bytearray()
        while True:
            try:
                chunk = sock.recv(4096)
            except socket.timeout:
                break
            if not chunk:
                break
            out.extend(chunk)
        return out.decode("utf-8", errors="replace")

    def _recv_until_prompt(self, sock: socket.socket) -> None:
        out = bytearray()
        while b"kproof> " not in out:
            chunk = sock.recv(4096)
            if not chunk:
                break
            out.extend(chunk)

    def query_bit(self, gm_line: str) -> int:
        payload_lines = ["submit-k", PROBE_DESC]
        payload_lines.extend([gm_line] * 128)
        payload_lines.append(PROBE_IV_HEX)
        payload_lines.append("16")
        payload_lines.append(self.probe_b64)
        payload_lines.append("")
        payload_lines.append("exit")
        payload = ("\n".join(payload_lines) + "\n").encode("ascii")

        with socket.create_connection((self.host, self.port), timeout=self.timeout) as sock:
            sock.settimeout(self.timeout)
            self._recv_until_prompt(sock)
            sock.sendall(payload)
            resp = self._recv_all(sock)

        m = re.search(r"debug sha256 plaintext:\s*([0-9a-f]{64})", resp, flags=re.I)
        if m:
            got = m.group(1).lower()
        else:
            m = re.search(r"with hash\s+([0-9a-f]{64})\s+was presented", resp, flags=re.I | re.S)
            if not m:
                raise RuntimeError("unable to parse probe response hash")
            got = m.group(1).lower()

        if got == self.sha0:
            return 0
        if got == self.sha1:
            return 1
        raise RuntimeError(f"probe hash mismatch: got {got}, expected {self.sha0} or {self.sha1}")


def bits_to_bytes(bits: list[int]) -> bytes:
    if len(bits) != 128:
        raise ValueError("need exactly 128 bits")
    out = bytearray(16)
    for i, b in enumerate(bits):
        if b not in (0, 1):
            raise ValueError("bit must be 0 or 1")
        if b == 1:
            out[i // 8] |= 1 << (7 - (i % 8))
    return bytes(out)


def main() -> int:
    ap = argparse.ArgumentParser(description="Recover transcript AES key via GM bit oracle")
    ap.add_argument("--transcript", default="transcript.txt", help="Path to recorded transcript")
    ap.add_argument("--host", default="192.168.1.100", help="kproof server host")
    ap.add_argument("--port", default=3649, type=int, help="kproof server port")
    ap.add_argument("--timeout", default=10.0, type=float, help="Socket timeout seconds")
    ap.add_argument("--out", default="extracted.bin", help="Output file for decrypted payload")
    args = ap.parse_args()

    tr = parse_transcript(args.transcript)
    oracle = kproof_oracle(args.host, args.port, args.timeout)

    rec_bits: list[int] = []
    for i, gm_line in enumerate(tr.gm_bits):
        bit = oracle.query_bit(gm_line)
        rec_bits.append(bit)
        print(f"[+] bit {i+1:03d}/128 = {bit}")

    key = bits_to_bytes(rec_bits)
    print(f"[+] recovered aes key: {key.hex()}")
    print(f"[+] transcript iv: {tr.iv.hex()}")

    if len(tr.ciphertext) % 16 != 0:
        raise RuntimeError("transcript ciphertext is not AES block aligned")
    pt_padded = aes_cbc_decrypt(tr.ciphertext, key, tr.iv)
    if tr.pt_len > len(pt_padded):
        raise RuntimeError("transcript plaintext length exceeds decrypted size")
    pt = pt_padded[: tr.pt_len]

    with open(args.out, "wb") as f:
        f.write(pt)
    print(f"[+] wrote {len(pt)} bytes to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
