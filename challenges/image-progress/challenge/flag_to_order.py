#!/usr/bin/env python3
import random


def main() -> None:
    flag = "CTF{matrixblocks}"
    used = []
    seen = set()
    for ch in flag:
        v = ord(ch)
        used.append(v)
        seen.add(v)
    print("\n".join(str(v) for v in used))
    remaining = [v for v in range(256) if v not in seen]
    random.shuffle(remaining)
    for v in remaining:
        print(v)


if __name__ == "__main__":
    main()
