#!/usr/bin/env python3
"""Find random Galois-LFSR masks by testing GF(2) polynomials.

Default behavior searches primitive polynomials (maximal period 2^LFSR_BITS - 1).
Use --irreducible-only to stop at irreducible polynomials.
"""

import argparse
import random
import time

# Hardcoded search parameters.
LFSR_BITS = 32  # Must match your intended LFSR width.
# Prime factors of (2^32 - 1) = 3 * 5 * 17 * 257 * 65537.
ORDER_PRIME_FACTORS = (3, 5, 17, 257, 65537)

if LFSR_BITS % 8 != 0:
    raise SystemExit("LFSR_BITS must be a multiple of 8")

DEGREE = LFSR_BITS


def poly_deg(p: int) -> int:
    return p.bit_length() - 1


def poly_mod(a: int, mod_poly: int) -> int:
    mod_deg = poly_deg(mod_poly)
    while a and poly_deg(a) >= mod_deg:
        a ^= mod_poly << (poly_deg(a) - mod_deg)
    return a


def poly_mul_mod(a: int, b: int, mod_poly: int, degree: int = DEGREE) -> int:
    out = 0
    while b:
        if b & 1:
            out ^= a
        b >>= 1
        a <<= 1
        if a & (1 << degree):
            a ^= mod_poly
    return out


def poly_pow_mod(base: int, exp: int, mod_poly: int, degree: int = DEGREE) -> int:
    out = 1
    while exp:
        if exp & 1:
            out = poly_mul_mod(out, base, mod_poly, degree)
        exp >>= 1
        if exp:
            base = poly_mul_mod(base, base, mod_poly, degree)
    return out


def poly_gcd(a: int, b: int) -> int:
    while b:
        a, b = b, poly_mod(a, b)
    return a


def is_irreducible(poly: int, degree: int = DEGREE) -> bool:
    x = 0b10
    power = x
    for _ in range(1, (degree // 2) + 1):
        power = poly_mul_mod(power, power, poly, degree)
        if poly_gcd(power ^ x, poly) != 1:
            return False

    check = x
    for _ in range(degree):
        check = poly_mul_mod(check, check, poly, degree)
    return check == x


def is_primitive(poly: int, degree: int = DEGREE) -> bool:
    if not is_irreducible(poly, degree):
        return False

    order = (1 << degree) - 1
    x = 0b10
    for q in ORDER_PRIME_FACTORS:
        if poly_pow_mod(x, order // q, poly, degree) == 1:
            return False
    return True


def random_poly(
    degree: int,
    rng: random.Random,
    min_terms: int,
    max_terms: int,
    exact_nonconstant_terms: int | None = None,
) -> int:
    # p(x) = x^degree + ... + 1 (constant term required for maximal-period candidates)
    # nonconstant terms include x^degree and selected middle terms x^e (1 <= e <= degree-1).
    if exact_nonconstant_terms is not None:
        if exact_nonconstant_terms < 1:
            raise ValueError("exact_nonconstant_terms must be >= 1")
        middle_count = exact_nonconstant_terms - 1
    else:
        middle_count = rng.randint(min_terms, max_terms)

    middle_exponents = rng.sample(range(1, degree), middle_count)

    poly = (1 << degree) | 1
    for e in middle_exponents:
        poly |= 1 << e
    return poly


def poly_to_galois_mask(poly: int, degree: int = DEGREE) -> int:
    # For right-shift Galois: mask bit (e-1) corresponds to polynomial term x^e, e>=1.
    mask = 0
    for e in range(1, degree + 1):
        if (poly >> e) & 1:
            mask |= 1 << (e - 1)
    return mask


def mask_to_taps(mask: int, degree: int = DEGREE) -> tuple[int, ...]:
    return tuple(bit for bit in range(degree - 1, -1, -1) if (mask >> bit) & 1)


def format_poly(poly: int, degree: int = DEGREE) -> str:
    terms = []
    for e in range(degree, -1, -1):
        if (poly >> e) & 1:
            if e == 0:
                terms.append("1")
            elif e == 1:
                terms.append("x")
            else:
                terms.append(f"x^{e}")
    return " + ".join(terms)


def main() -> int:
    parser = argparse.ArgumentParser(description=f"Find random {LFSR_BITS}-bit Galois LFSR masks")
    parser.add_argument("--seed", type=int, help="RNG seed for reproducible search")
    parser.add_argument(
        "--min-terms",
        type=int,
        default=2,
        help="Minimum number of random middle polynomial terms",
    )
    parser.add_argument(
        "--max-terms",
        type=int,
        default=8,
        help="Maximum number of random middle polynomial terms",
    )
    parser.add_argument(
        "--num-taps",
        type=int,
        help="Exact number of 1-bits in Galois TAP_MASK (overrides min/max terms)",
    )
    parser.add_argument("--max-tries", type=int, default=200000, help="Search attempts before giving up")
    parser.add_argument("--irreducible-only", action="store_true", help="Accept irreducible instead of primitive")
    args = parser.parse_args()

    if args.min_terms < 0 or args.max_terms < args.min_terms:
        raise SystemExit("Invalid term bounds")

    exact_nonconstant_terms = None
    if args.num_taps is not None:
        if args.num_taps < 1 or args.num_taps > DEGREE:
            raise SystemExit(f"--num-taps must be in [1, {DEGREE}]")
        exact_nonconstant_terms = args.num_taps

    rng = random.Random(args.seed)
    test_fn = is_irreducible if args.irreducible_only else is_primitive

    start = time.time()
    for i in range(1, args.max_tries + 1):
        poly = random_poly(
            DEGREE,
            rng,
            args.min_terms,
            args.max_terms,
            exact_nonconstant_terms=exact_nonconstant_terms,
        )
        if test_fn(poly, DEGREE):
            tap_mask = poly_to_galois_mask(poly, DEGREE)
            taps = mask_to_taps(tap_mask, DEGREE)
            mode = "irreducible" if args.irreducible_only else "primitive (max period)"
            print(f"Found {mode} polynomial after {i} tries")
            print(f"Polynomial: {format_poly(poly, DEGREE)}")
            print(f"Polynomial bits: 0x{poly:x}")
            print(f"Galois TAP_MASK: 0x{tap_mask:0{DEGREE // 4}x}")
            print(f"Mask tap bit positions: {taps}")
            print(f"Tap count: {len(taps)}")
            print(f"Elapsed: {time.time() - start:.3f}s")
            return 0

    print(f"No match found in {args.max_tries} tries")
    if not args.irreducible_only:
        print(
            "If this keeps failing, verify ORDER_PRIME_FACTORS matches 2^LFSR_BITS - 1 "
            "or use --irreducible-only."
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
