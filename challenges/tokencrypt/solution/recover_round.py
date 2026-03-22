#!/usr/bin/env python3
"""Recover one 16-round inverse for TokenCrypt using a slide-style setup.

This file is written as an attack helper and as a tutorial reference.

Cipher structure at 16 rounds:
    y = F(x) = A(C_s(x))

Where:
    - C_s is a 16-round Feistel core keyed only by 16-bit s.
    - A is an affine map over GF(2): A(z) = M*z XOR b.
      M is 24x24 binary invertible matrix, b is 24-bit vector.

Why this is attackable:
    1. If we guess s, we can compute z = C_s(x) for every known plaintext x.
    2. For the correct s, relation y = M*z XOR b is linear/affine in unknowns.
    3. 25 independent samples are enough to solve for all affine unknowns
       (24 matrix columns + 1 offset vector).
    4. We validate against all pairs to reject wrong s guesses.
    5. Once (s, M, b) are recovered, we can invert one 16-round block.
"""

from __future__ import annotations

import argparse
import random
import sys

import tokencrypt


MASK24 = tokencrypt.MASK24


def build_independent_set(vectors: list[int], needed: int = 25) -> list[int]:
    """Pick indices of linearly independent 25-bit vectors.

    We solve affine equations using rows shaped as [z_bits || 1].
    The trailing 1 encodes the affine constant term (b).
    """
    basis = [0] * 25
    indices: list[int] = []

    for idx, v0 in enumerate(vectors):
        v = v0
        for b in range(24, -1, -1):
            if ((v >> b) & 1) == 0:
                continue
            if basis[b]:
                v ^= basis[b]
            else:
                basis[b] = v
                indices.append(idx)
                break
        if len(indices) >= needed:
            return indices

    return indices


def solve_affine(vectors: list[int], outputs: list[int], basis_indices: list[int]) -> list[int] | None:
    """
    Solve A*U = B over GF(2), where:
      - A rows are 25-bit vectors: [z_bits || 1]
      - B rows are 24-bit outputs
      - U is 25 vectors of 24 bits:
            U[0..23] = linear columns
            U[24]    = affine constant b
    Returns U or None if singular.

    Intuition:
    - Each known pair contributes one equation in GF(2):
          [z_bits || 1] * U = y_bits
    - We solve 25 equations to recover 25 unknown 24-bit vectors.
    """
    if len(basis_indices) < 25:
        return None

    lhs = [vectors[i] for i in basis_indices[:25]]
    rhs = [outputs[i] & MASK24 for i in basis_indices[:25]]

    # Gauss-Jordan elimination over GF(2):
    # - XOR is "addition/subtraction"
    # - swapping rows is allowed
    # We force pivots column-by-column to transform lhs -> identity.
    for col in range(25):
        pivot = None
        for r in range(col, 25):
            if (lhs[r] >> col) & 1:
                pivot = r
                break
        if pivot is None:
            return None
        if pivot != col:
            lhs[col], lhs[pivot] = lhs[pivot], lhs[col]
            rhs[col], rhs[pivot] = rhs[pivot], rhs[col]

        for r in range(25):
            if r != col and ((lhs[r] >> col) & 1):
                lhs[r] ^= lhs[col]
                rhs[r] ^= rhs[col]

    # lhs is now identity, so rhs directly contains the solved variables.
    return [v & MASK24 for v in rhs]


def affine_apply_from_cols(z: int, cols_and_b: list[int]) -> int:
    """Apply y = M*z xor b where M is represented by 24 column vectors.

    Representation note:
    - cols_and_b[0..23] are matrix columns.
    - cols_and_b[24] is b.
    """
    y = cols_and_b[24]
    bits = z & MASK24
    while bits:
        lsb = bits & -bits
        j = lsb.bit_length() - 1
        y ^= cols_and_b[j]
        bits ^= lsb
    return y & MASK24


def cols_to_rows(cols: list[int]) -> list[int]:
    """Convert solved matrix from column form into tokencrypt's row-mask form."""
    rows = [0] * 24
    for col_idx, col_bits in enumerate(cols):
        for row_idx in range(24):
            if (col_bits >> row_idx) & 1:
                rows[row_idx] |= (1 << col_idx)
    return [r & MASK24 for r in rows]


def recover_round_components(pairs: list[tuple[int, int]]) -> tuple[int, int, list[int], list[int]]:
    """
    Recover (s, b24, M_rows, Minv_rows) from known pairs (x, y).

    High-level attack loop:
    1. Try every s in 0..65535.
    2. Compute z_i = C_s(x_i) under the guess.
    3. Solve affine layer y_i = M*z_i XOR b.
    4. Verify solved affine map on all pairs.
    5. If it matches all data, we found the correct one-round structure.
    """
    xs = [x & MASK24 for x, _ in pairs]
    ys = [y & MASK24 for _, y in pairs]

    for s_guess in range(1 << 16):
        # Under an s guess, Feistel core output z is known for each plaintext.
        z_vals = [tokencrypt._c_encrypt(x, s_guess, rounds=16) for x in xs]

        # Add a constant 1-bit so affine constant b is solved in same system.
        vectors = [(z | (1 << 24)) for z in z_vals]  # [z_bits || 1]
        basis_idx = build_independent_set(vectors, needed=25)
        coeffs = solve_affine(vectors, ys, basis_idx)
        if coeffs is None:
            continue

        # Fast rejection step: wrong s guesses almost never satisfy all pairs.
        if all(affine_apply_from_cols(z, coeffs) == y for z, y in zip(z_vals, ys)):
            b24 = coeffs[24]
            m_cols = coeffs[:24]
            m_rows = cols_to_rows(m_cols)
            minv_rows = tokencrypt._mat_inv_rows(m_rows)
            return s_guess, b24, m_rows, minv_rows

    raise RuntimeError("Failed to recover round components. Try collecting more pairs.")


def invert_one_round(y: int, s: int, b24: int, minv_rows: list[int]) -> int:
    """Invert one F block once attack recovered its parameters.

    Since y = A(C_s(x)), inverse is:
        x = C_s^-1(A^-1(y))
          = C_s^-1(M^-1*(y XOR b))
    """
    z = tokencrypt._mat_mul_rows(minv_rows, (y ^ b24) & MASK24)
    return tokencrypt._c_decrypt(z, s, rounds=16) & MASK24


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Recover tokencrypt one-round inverse parameters from encrypt(..., rounds=16) pairs."
    )
    parser.add_argument("--pairs", type=int, default=64, help="Number of chosen-plaintext pairs to collect.")
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Optional PRNG seed for reproducible plaintext sampling.",
    )
    args = parser.parse_args()

    if args.pairs < 25:
        print("error: need at least 25 pairs to solve affine parameters", file=sys.stderr)
        return 1

    # Build a random challenge instance and sanity-check it first.
    tokencrypt.key()
    tokencrypt.test()

    rng = random.Random(args.seed)
    seen = set()
    xs: list[int] = []
    while len(xs) < args.pairs:
        x = rng.getrandbits(24)
        if x in seen:
            continue
        seen.add(x)
        xs.append(x)

    # Oracle access the attacker gets: 16-round encryption queries.
    pairs = [(x, tokencrypt.encrypt(x, rounds=16)) for x in xs]

    s, b24, m_rows, minv_rows = recover_round_components(pairs)


    # Final correctness check: recovered inverse should undo random samples.
    ok = True
    for _ in range(32):
        pt = rng.getrandbits(24)
        ct = tokencrypt.encrypt(pt, rounds=16)
        rt = invert_one_round(ct, s, b24, minv_rows)
        if rt != pt:
            ok = False
            break
    print(f"one-round inverse  = {ok}")

    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
