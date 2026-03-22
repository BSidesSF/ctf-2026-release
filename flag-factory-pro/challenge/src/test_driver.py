#!/usr/bin/env python3
import os
import select
import subprocess
import sys
import time

BEGIN_MARKER = "-----BEGIN REGISTRATION REQUEST-----"
END_MARKER = "-----END REGISTRATION REQUEST-----"
PROMPT = "ffpro> "
KEY_PROMPT = "Enter registration key: "


def read_until(fd, token, timeout=10.0):
    deadline = time.time() + timeout
    chunks = []
    buffer = ""
    while token not in buffer:
        remaining = deadline - time.time()
        if remaining <= 0:
            raise TimeoutError(f"Timeout waiting for {token!r}")
        ready, _, _ = select.select([fd], [], [], remaining)
        if not ready:
            continue
        data = os.read(fd, 4096)
        if not data:
            break
        text = data.decode("utf-8", errors="replace")
        chunks.append(text)
        buffer += text
    return "".join(chunks)


def extract_certificate(output):
    lines = output.splitlines()
    if BEGIN_MARKER not in lines or END_MARKER not in lines:
        raise ValueError("Registration certificate not found in output")
    start = lines.index(BEGIN_MARKER)
    end = lines.index(END_MARKER)
    cert_lines = lines[start:end + 1]
    return "\n".join(cert_lines) + "\n"


def run_solver(certificate):
    proc = subprocess.run(
        ["./solve.py"],
        input=certificate,
        text=True,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "Solver failed")
    lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    if not lines:
        raise RuntimeError("Solver did not return a key")
    return lines[-1]


def run_once():
    master_fd, slave_fd = os.openpty()
    proc = subprocess.Popen(
        ["./ffpro"],
        stdin=slave_fd,
        stdout=slave_fd,
        stderr=slave_fd,
        close_fds=True,
    )
    os.close(slave_fd)

    try:
        read_until(master_fd, PROMPT)
        os.write(master_fd, b"register\n")

        output = read_until(master_fd, KEY_PROMPT)
        certificate = extract_certificate(output)
        key = run_solver(certificate)
        print(key)

        os.write(master_fd, (key + "\n").encode("ascii"))
        result = read_until(master_fd, PROMPT)

        if "Registration accepted" not in result:
            raise RuntimeError("Registration failed")

        os.write(master_fd, b"makeflag\n")
        flag_output = read_until(master_fd, PROMPT)
        flag_lines = []
        for line in flag_output.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith("ffpro>"):
                continue
            if stripped.startswith("WARNING:"):
                continue
            flag_lines.append(stripped)
        if flag_lines:
            print(flag_lines[-1])

        os.write(master_fd, b"exit\n")
        proc.wait(timeout=5)
    finally:
        os.close(master_fd)


def main():
    if len(sys.argv) > 2:
        print("Usage: test_driver.py [count]", file=sys.stderr)
        return 2

    runs = 100
    if len(sys.argv) == 2:
        try:
            runs = int(sys.argv[1])
        except ValueError:
            print("Count must be an integer", file=sys.stderr)
            return 2
        if runs < 1:
            print("Count must be at least 1", file=sys.stderr)
            return 2

    for i in range(runs):
        try:
            run_once()
        except Exception as exc:
            print(f"Test failed on iteration {i + 1}: {exc}", file=sys.stderr)
            return 1

    print(f"Registration validated ({runs} runs)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
