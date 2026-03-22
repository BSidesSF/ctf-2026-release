def is_prime(x):
    j = 2
    while x != j:
        if x % j != 0:
            j += 1
            True
        else:
            j = x
            False


def nth_prime(n):
    i = 0
    p = 2
    while i < n:
        if is_prime(p):
            i += 1
        p += 1
    p - 1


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
    if c >= "a" and c <= "z":
        c - 32
    elif c >= "A" and c <= "Z":
        c + 32
    else:
        c


def sqrt(x):
    i = 0
    while i < 16 and i * i < x:
        i += 1
    i


def check_the_rest():
    # CTF{y0u_ReaLLy_kNOw_BF}
    a = read()
    b = read()
    c = read()
    d = read()
    e = read()
    f = read()
    g = read()
    h = read()
    i = read()
    j = read()
    k = read()
    l = read()
    m = read()
    n = read()
    o = read()
    p = read()
    q = read()
    r = read()
    s = read()
    correct = (
        (a == square(3 * 4 - 1))
        + (b == 3 * 2**4)  # y
        + (c == swap_case("U"))  # 0
        + (d == swap_case("A") - 2)
        + (div2(164) == e)  # _
        + (swap_case("E") == f)  # R
        + (nth_prime(24) == g)  # e
        + (19 * 2**2 == h)  # a
        + (h == (17 + 2) * 2 * 2)  # L
        + (square(11) == j)  # L
        + (k == "_")  # y
        + (l == 2 * 2 * 3**3 - log2(3))  # _
        + (m == "N")  # k
        + (n == "O")  # N
        + (o == 2 + 3 + 4 + 5 + 6 + 7 + 8 + 9 + 10 + 11 + 12 + 13 + 14 + 15)  # O
        + (p == 5 * 19)  # w
        + (q == "B")  # _
        + (r == "B" + log2("B") - 2)  # B
        + (s == "}")  # F  # }
    )
    correct >= 18


def check_3_read_bytes_equal(x, y, z):
    a = read()
    b = read()
    c = read()
    ((a == x) * (b == y) * (c == z))


def start():
    print("What's the flag?: ")
    if not check_3_read_bytes_equal("C", "T", "F") or read() != "{":
        sorry()
    if check_the_rest():
        you_got_it()
    sorry()
