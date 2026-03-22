"""
Here's a mostly automated solution to part 1!

The .bf code is compiled from non-bf code *BUT* is not obfuscated 
so raw byte values, like 65 (for the 'A' character) will show up in the code like:
+++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++>

This script is kind of like the strings utility but specific to this style of bf code.
"""

import re
import string
import sys


def main(argv: list[str]) -> None:
    with open("i_love_my_bf_part1.bf" if len(argv) <= 1 else argv[1]) as f:
        for line in f:
            line = line.strip()
            if re.match(r"^\+*>$", line):
                c = chr(line.count("+"))
                if c in string.printable:
                    print(end=c)
    print()


if __name__ == "__main__":
    main(sys.argv)
