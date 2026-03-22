def xor(a, b):
    x1 = (a % 2) * (1 - (b % 2)) + (1 - (a % 2)) * (b % 2)
    a /= 2
    b /= 2
    x2 = (a % 2) * (1 - (b % 2)) + (1 - (a % 2)) * (b % 2)
    a /= 2
    b /= 2
    x4 = (a % 2) * (1 - (b % 2)) + (1 - (a % 2)) * (b % 2)
    a /= 2
    b /= 2
    x8 = (a % 2) * (1 - (b % 2)) + (1 - (a % 2)) * (b % 2)
    a /= 2
    b /= 2
    x16 = (a % 2) * (1 - (b % 2)) + (1 - (a % 2)) * (b % 2)
    a /= 2
    b /= 2
    x32 = (a % 2) * (1 - (b % 2)) + (1 - (a % 2)) * (b % 2)
    a /= 2
    b /= 2
    x64 = (a % 2) * (1 - (b % 2)) + (1 - (a % 2)) * (b % 2)
    a /= 2
    b /= 2
    x128 = (a % 2) * (1 - (b % 2)) + (1 - (a % 2)) * (b % 2)
    x1 + x2 * 2 + x4 * 4 + x8 * 8 + x16 * 16 + x32 * 32 + x64 * 64 + x128 * 128


def print_num(x):
    if x >= 100:
        print(x / 100 + "0")
    if x >= 10:
        print(x / 10 % 10 + "0")
    print(x % 10 + "0")


def you_got_it():
    print("You got it!\n")
    exit()


def square(x):
    x * x


def is_digit(c):
    "0" <= c and c <= "9"


def read_num():
    c = read()
    result = 0
    while is_digit(c):
        result = result * 10 + (c - "0")
        c = read()
    result


def sorry():
    print("Sorry...\n")
    exit()


def swap_case(c):
    xor(c, 32 * ((c >= "a" and c <= "z") or (c >= "A" and c <= "Z")))


def check_4_read_bytes_equal_make():
    m = read()
    (
        m == 100 + 2 * 5 - 1 and read() == m - m // 9 and read() == m - 2 and read() == m - log2(255) - 1  # m  # a  # k
    )  # e


def sqrt(x):
    i = 0
    while i < 16 and i * i < x:
        i += 1
    i


def check_the_rest():
    e = "e"
    (
        check_3_read_bytes_equal("B", "F", "_")
        and check_4_read_bytes_equal_make()
        and read() == 5 * (230 / 10)
        and read() == "_"  # "s"
        and check_3_read_bytes_equal(swap_case("M"), swap_case("Y"), swap_case("_"))  # _
        and read() == 2**3 * 13
        and read() == e  # h
        and read() == "a"  # e
        and read() == 2 * 3 * 19  # a
        and read() == e + e // 7 + 1  # "r"
        and read() == 5 * 19  # t
        and read() == 10**2 - sqrt(9)  # "_"
        and read() == square(2) * square(5) - 1  # a
        and read() == e + log2(14)  # "c"
        and read() == e  # h
        and read() == 5**3  # e
        and 1  # }
    )


def check_3_read_bytes_equal(x, y, z):
    # a = read()
    # b = read()
    # c = read()
    # ((a == x) * (b == y) * (c == z))
    ((read() == x) and (read() == y) and (read() == z))


def start():
    print("What's the flag?: ")
    if not check_3_read_bytes_equal("A" + 2, 2 * 2 * 3 * 7, "F") or read() != div2(247):
        sorry()
    if check_the_rest():
        you_got_it()
    sorry()
