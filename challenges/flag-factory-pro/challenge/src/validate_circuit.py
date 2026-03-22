#!/usr/bin/env python3
import base64
import sys

ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ012345"


def bits_to_key(bits):
    chars = []
    for i in range(0, 125, 5):
        val = 0
        for j in range(5):
            val = (val << 1) | (1 if bits[i + j] else 0)
        chars.append(ALPHABET[val])
    groups = ["".join(chars[i:i + 5]) for i in range(0, 25, 5)]
    return "-".join(groups)


def main():
    if len(sys.argv) != 2:
        print("Usage: validate_circuit.py <base64_file>", file=sys.stderr)
        return 2

    path = sys.argv[1]
    try:
        with open(path, "r", encoding="ascii") as f:
            lines = [line.strip() for line in f]
    except OSError as exc:
        print(f"Failed to read {path}: {exc}", file=sys.stderr)
        return 2

    begin_marker = "-----BEGIN REGISTRATION REQUEST-----"
    end_marker = "-----END REGISTRATION REQUEST-----"
    if begin_marker in lines and end_marker in lines:
        start = lines.index(begin_marker) + 1
        end = lines.index(end_marker)
        b64_data = "".join(lines[start:end])
    else:
        b64_data = "".join(lines)

    try:
        blob = base64.b64decode(b64_data, validate=True)
    except Exception as exc:
        print(f"Invalid base64 data: {exc}", file=sys.stderr)
        return 2

    if len(blob) != 1625:
        if len(blob) < 1625:
            print("Circuit blob too short", file=sys.stderr)
        else:
            print("Circuit blob has extra data", file=sys.stderr)
        return 2

    bits = [1 if b else 0 for b in blob[:125]]
    wires = bits[:] + [0] * 250

    offset = 125
    for i in range(250):
        w1 = (blob[offset] << 8) | blob[offset + 1]
        w2 = (blob[offset + 2] << 8) | blob[offset + 3]
        gate = blob[offset + 4]
        expected = 1 if blob[offset + 5] else 0
        offset += 6

        if w1 >= len(wires) or w2 >= len(wires):
            print(f"Invalid wire index at gate {i}", file=sys.stderr)
            return 2

        a = 1 if wires[w1] else 0
        b = 1 if wires[w2] else 0

        if gate == 0:
            result = a & b
        elif gate == 1:
            result = a | b
        elif gate == 2:
            result = a ^ b
        elif gate == 3:
            result = 0 if (a & b) else 1
        elif gate == 4:
            result = 0 if (a | b) else 1
        elif gate == 5:
            result = 0 if (a ^ b) else 1
        elif gate == 6:
            result = (0 if a else 1) | b
        elif gate == 7:
            result = a & (0 if b else 1)
        else:
            print(f"Invalid gate type {gate} at index {i}", file=sys.stderr)
            return 2

        wires[125 + i] = result
        if result != expected:
            print(f"Gate validation failed at index {i}", file=sys.stderr)
            return 2

    key = bits_to_key(bits)
    print("Validation passed")
    print(key)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
