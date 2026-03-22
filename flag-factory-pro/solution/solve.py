#!/usr/bin/env python3
import base64
import sys

from z3 import And, Bool, BoolVal, Not, Or, Solver, Xor, sat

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


def parse_base64_lines(lines):
    begin_marker = "-----BEGIN REGISTRATION REQUEST-----"
    end_marker = "-----END REGISTRATION REQUEST-----"
    if begin_marker in lines and end_marker in lines:
        start = lines.index(begin_marker) + 1
        end = lines.index(end_marker)
        b64_data = "".join(lines[start:end])
    else:
        b64_data = "".join(lines)

    try:
        return base64.b64decode(b64_data, validate=True)
    except Exception as exc:
        raise RuntimeError(f"Invalid base64 data: {exc}") from exc


def gate_expr(a, b, gate):
    if gate == 0:
        return And(a, b)
    if gate == 1:
        return Or(a, b)
    if gate == 2:
        return Xor(a, b)
    if gate == 3:
        return Not(And(a, b))
    if gate == 4:
        return Not(Or(a, b))
    if gate == 5:
        return Not(Xor(a, b))
    if gate == 6:
        return Or(Not(a), b)
    if gate == 7:
        return And(a, Not(b))
    raise ValueError(f"Invalid gate type {gate}")


def main():
    if len(sys.argv) == 2:
        path = sys.argv[1]
        try:
            with open(path, "r", encoding="ascii") as f:
                lines = [line.strip() for line in f]
        except OSError as exc:
            print(f"Failed to read {path}: {exc}", file=sys.stderr)
            return 2
    elif len(sys.argv) == 1:
        data = sys.stdin.read()
        lines = [line.strip() for line in data.splitlines()]
    else:
        print("Usage: solve.py [registration_request_file]", file=sys.stderr)
        return 2

    try:
        blob = parse_base64_lines(lines)
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        return 2

    if len(blob) != 1500:
        print("Unexpected circuit blob length", file=sys.stderr)
        return 2
    offset = 0

    wires = [Bool(f"w{i}") for i in range(375)]
    solver = Solver()

    for i in range(250):
        w1 = (blob[offset] << 8) | blob[offset + 1]
        w2 = (blob[offset + 2] << 8) | blob[offset + 3]
        gate = blob[offset + 4]
        expected = 1 if blob[offset + 5] else 0
        offset += 6

        if w1 >= len(wires) or w2 >= len(wires):
            print(f"Invalid wire index at gate {i}", file=sys.stderr)
            return 2

        expr = gate_expr(wires[w1], wires[w2], gate)
        solver.add(wires[125 + i] == expr)
        solver.add(wires[125 + i] == BoolVal(bool(expected)))

    if solver.check() != sat:
        print("Circuit is unsatisfiable", file=sys.stderr)
        return 2

    model = solver.model()
    key_bits = [1 if model.evaluate(wires[i], model_completion=True) else 0 for i in range(125)]
    print(bits_to_key(key_bits))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
