#!/usr/bin/env python3

from z3 import *

FLAG="HYPOAXIS"

SIZE = 16
BOX = 4
MIN_VAL = 0
MAX_VAL = 15

# 16x16 matrix of integer variables
X = [[Int("x_%s_%s" % (i + 1, j + 1)) for j in range(SIZE)]
     for i in range(SIZE)]

# each cell contains a value in {0, ..., 15}
cells_c  = [And(MIN_VAL <= X[i][j], X[i][j] <= MAX_VAL)
            for i in range(SIZE) for j in range(SIZE)]

# each row contains a digit at most once
rows_c   = [Distinct(X[i]) for i in range(SIZE)]

# each column contains a digit at most once
cols_c   = [Distinct([X[i][j] for i in range(SIZE)])
            for j in range(SIZE)]

# each 4x4 square contains a digit at most once
sq_c     = [Distinct([X[BOX * i0 + i][BOX * j0 + j]
                      for i in range(BOX) for j in range(BOX)])
            for i0 in range(BOX) for j0 in range(BOX)]

sudoku_c = cells_c + rows_c + cols_c + sq_c

# sudoku instance, we use '-1' for empty cells
flag_hex = FLAG.encode("ascii").hex()
diag = [int(ch, 16) for ch in flag_hex]
if len(diag) != SIZE:
    raise ValueError("FLAG must be 8 ASCII chars to produce 16 hex digits")
instance = tuple(
    tuple(diag[i] if i == j else -1 for j in range(SIZE))
    for i in range(SIZE)
)

instance_c = [If(instance[i][j] == -1,
                 True,
                 X[i][j] == instance[i][j])
              for i in range(SIZE) for j in range(SIZE)]

s = Solver()
s.add(sudoku_c + instance_c)
if s.check() == sat:
    m = s.model()
    r = [[m.evaluate(X[i][j]) for j in range(SIZE)]
         for i in range(SIZE)]
    print_matrix(r)
else:
    print("failed to solve")
