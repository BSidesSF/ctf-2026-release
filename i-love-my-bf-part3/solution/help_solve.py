import itertools
import string
import sys
from typing import Iterator


MAX_CELL_VALUE = 256
EQ_INSTRUCTION = "\n<[-<->] +<[>-<[-]]>[-<+>]\n"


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


def run_bf(
    bf_str: str, in_file: Iterator[int], matching_braces: dict[int, int], stack=None, index=0, bf_index=0
) -> None:
    if stack is None:
        stack = [0] * 60
    j = bf_index
    already_printed = set()
    comparison_instructions = frozenset(
        i
        for i in range(len(bf_str) - len(EQ_INSTRUCTION))
        if bf_str[i:i + len(EQ_INSTRUCTION)].startswith(EQ_INSTRUCTION)
    )
    print(f"{'inst':>6s}  {'lhs':>4s}  {'rhs':<4s}  printable")
    flag = ""
    while j < len(bf_str):
        # Print out debug info when comparisons are detected
        if j in comparison_instructions and j not in already_printed:
            # If the next "instruction" is an equal comparison,
            # then output the bytes that we are comparing against.
            lhs = chr(stack[index - 2])
            rhs = chr(stack[index - 1])
            if lhs in string.printable:
                flag += lhs
            elif rhs in string.printable:
                flag += rhs
            is_printable = lhs in string.printable or rhs in string.printable
            print(f"{j: 6d}  {repr(lhs)[1:-1]:>4s}  {repr(rhs)[1:-1]:<4s}  {'*' if is_printable else ' '}  {flag=}")
            already_printed.add(j)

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
            try:
                stack[index] = next(in_file) % MAX_CELL_VALUE
            except StopIteration:
                return
        elif c == "]":
            if stack[index]:
                j = matching_braces[j]
        elif c == "[":
            if not stack[index]:
                j = matching_braces[j]
        j += 1


def main(argv: list[str]) -> None:
    bf_path = "i_love_my_bf_part3.bf" if len(argv) <= 1 else argv[1]
    bf_user_input = itertools.chain("CTF{".encode(), itertools.repeat(0)) if len(argv) <= 2 else iter(argv[2].encode())
    with open(bf_path) as f:
        bf = f.read()
    matching_braces = matching_brace_dict(bf)

    run_bf(bf, bf_user_input, matching_braces)


if __name__ == "__main__":
    main(sys.argv)
