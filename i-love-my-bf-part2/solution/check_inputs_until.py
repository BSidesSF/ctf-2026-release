import itertools
import string
import sys
from typing import Iterator


MAX_CELL_VALUE = 256
PRINTABLE_BYTES = tuple(ord(b) for b in string.printable)
# Optionally, sort the chars that are in the flag first, so this code runs faster.
# You can comment this out and the code will run the same... just slower
PRINTABLE_BYTES = tuple(
    sorted(PRINTABLE_BYTES, key=lambda b: "CTF{BF_makes_my_heart_ache}".count(chr(b)), reverse=True)
)


def matching_brace_dict(bf_str: str) -> dict[int, int]:
    matching_brace = {}
    brace_poss = []
    for j, c in enumerate(bf_str):
        if c == "[":
            brace_poss.append(j)
        elif c == "]":
            matching_brace[j] = brace_poss[-1]
            matching_brace[brace_poss.pop()] = j
    return matching_brace


def bytes_read_running_bf(
    bf_str: str, in_file: Iterator[int], matching_braces: dict[int, int], stack=None, index=0, bf_index=0
) -> int:
    if stack is None:
        stack = [0] * 60
    bytes_read = 0
    j = bf_index
    while j < len(bf_str):
        c = bf_str[j]
        if c == ">":
            index += 1
        elif c == "<":
            index -= 1
        elif c == "+":
            stack[index] = (stack[index] + 1) % MAX_CELL_VALUE
        elif c == "-":
            stack[index] = (stack[index] - 1) % MAX_CELL_VALUE
        elif c == ".":
            # print(end=chr(stack[index]))
            pass
        elif c == ",":
            bytes_read += 1
            try:
                stack[index] = next(in_file) % MAX_CELL_VALUE
            except StopIteration:
                return bytes_read
        elif c == "]":
            if stack[index]:
                j = matching_braces[j]
        elif c == "[":
            if not stack[index]:
                j = matching_braces[j]
        j += 1
    return bytes_read


def main(argv: list[str]) -> None:
    with open("i_love_my_bf_part2.bf" if len(argv) <= 1 else argv[1]) as f:
        bf = f.read()
    matching_braces = matching_brace_dict(bf)

    def byte_that_causes_more_reads(inputs) -> int | None:
        baseline_bytes_read = bytes_read_running_bf(bf, itertools.chain(inputs, (PRINTABLE_BYTES[0],)), matching_braces)

        for b in PRINTABLE_BYTES[1:]:
            bytes_read = bytes_read_running_bf(bf, itertools.chain(inputs, (b,)), matching_braces)
            if bytes_read > baseline_bytes_read:
                return b
            elif bytes_read < baseline_bytes_read:
                return PRINTABLE_BYTES[0]

        return None

    inputs = list(map(ord, "CTF{"))
    while True:
        b = byte_that_causes_more_reads(inputs)
        if b is None:
            print("Can't find any more bytes that cause more reads.")
            break
        inputs.append(b)
        print("Flag prefix:", "".join(map(chr, inputs)))


if __name__ == "__main__":
    main(sys.argv)
