#!/usr/bin/env python3

import itertools

SIZE = 16
BOX = 4
ALL_VALUES = list(range(SIZE))
ALL_MASK = (1 << SIZE) - 1


grid = [[4, 10, 14, 7, 1, 13, 11, 3, 0, 6, 12, 2, 9, 5, 15, 8],
 [0, 8, 6, 15, 10, 4, 14, 2, 9, 5, 13, 7, 3, 11, 1, 12],
 [2, 12, 5, 1, 9, 7, 0, 8, 15, 3, 4, 11, 13, 14, 6, 10],
 [13, 3, 11, 9, 6, 15, 12, 5, 10, 14, 8, 1, 2, 7, 0, 4],
 [12, 15, 10, 4, 5, 8, 13, 7, 6, 11, 14, 9, 0, 2, 3, 1],
 [8, 14, 1, 3, 11, 0, 10, 9, 12, 7, 2, 15, 6, 4, 13, 5],
 [9, 11, 2, 6, 14, 12, 4, 1, 13, 0, 3, 5, 15, 8, 10, 7],
 [5, 7, 0, 13, 3, 2, 6, 15, 8, 4, 1, 10, 14, 12, 9, 11],
 [7, 0, 3, 8, 15, 11, 1, 14, 4, 9, 10, 12, 5, 6, 2, 13],
 [11, 13, 12, 2, 0, 5, 8, 10, 14, 1, 15, 6, 7, 3, 4, 9],
 [14, 4, 9, 10, 12, 3, 2, 6, 7, 13, 5, 0, 11, 1, 8, 15],
 [1, 6, 15, 5, 13, 9, 7, 4, 3, 2, 11, 8, 10, 0, 12, 14],
 [10, 9, 7, 14, 8, 1, 15, 0, 5, 12, 6, 3, 4, 13, 11, 2],
 [3, 1, 8, 11, 4, 10, 5, 13, 2, 15, 0, 14, 12, 9, 7, 6],
 [6, 2, 4, 12, 7, 14, 3, 11, 1, 10, 9, 13, 8, 15, 5, 0],
 [15, 5, 13, 0, 2, 6, 9, 12, 11, 8, 7, 4, 1, 10, 14, 3]]

expected_solution = [row[:] for row in grid]
for i in range(SIZE):
    grid[i][i] = -1


def validate_grid(grid_values):
    if len(grid_values) != SIZE:
        return False
    for row in grid_values:
        if len(row) != SIZE:
            return False
        for val in row:
            if val != -1 and (val < 0 or val >= SIZE):
                return False

    for i in range(SIZE):
        if not unit_is_valid(grid_values[i]):
            return False
        col = [grid_values[r][i] for r in range(SIZE)]
        if not unit_is_valid(col):
            return False

    for box_r in range(0, SIZE, BOX):
        for box_c in range(0, SIZE, BOX):
            unit = []
            for r in range(box_r, box_r + BOX):
                for c in range(box_c, box_c + BOX):
                    unit.append(grid_values[r][c])
            if not unit_is_valid(unit):
                return False
    return True


def unit_is_valid(values):
    seen = set()
    for val in values:
        if val == -1:
            continue
        if val in seen:
            return False
        seen.add(val)
    return True


def build_peers():
    peers = [[set() for _ in range(SIZE)] for _ in range(SIZE)]
    for r in range(SIZE):
        for c in range(SIZE):
            for k in range(SIZE):
                if k != c:
                    peers[r][c].add((r, k))
                if k != r:
                    peers[r][c].add((k, c))
            br = (r // BOX) * BOX
            bc = (c // BOX) * BOX
            for rr in range(br, br + BOX):
                for cc in range(bc, bc + BOX):
                    if rr != r or cc != c:
                        peers[r][c].add((rr, cc))
    return peers


PEERS = build_peers()


def value_to_mask(val):
    return 1 << val


def mask_to_values(mask):
    return [v for v in ALL_VALUES if mask & (1 << v)]


def count_bits(mask):
    return mask.bit_count()


def build_candidates(grid_values):
    row_used = [0] * SIZE
    col_used = [0] * SIZE
    box_used = [0] * SIZE
    for r in range(SIZE):
        for c in range(SIZE):
            val = grid_values[r][c]
            if val == -1:
                continue
            bit = value_to_mask(val)
            row_used[r] |= bit
            col_used[c] |= bit
            b = (r // BOX) * BOX + (c // BOX)
            box_used[b] |= bit
    candidates = [[0] * SIZE for _ in range(SIZE)]
    for r in range(SIZE):
        for c in range(SIZE):
            val = grid_values[r][c]
            if val == -1:
                b = (r // BOX) * BOX + (c // BOX)
                used = row_used[r] | col_used[c] | box_used[b]
                candidates[r][c] = ALL_MASK & ~used
            else:
                candidates[r][c] = value_to_mask(val)
    return candidates


def place_value(grid_values, candidates, r, c, val):
    grid_values[r][c] = val
    mask = value_to_mask(val)
    candidates[r][c] = mask
    for pr, pc in PEERS[r][c]:
        if grid_values[pr][pc] == -1 and (candidates[pr][pc] & mask):
            candidates[pr][pc] &= ~mask


def apply_naked_singles(grid_values, candidates):
    changed = False
    for r in range(SIZE):
        for c in range(SIZE):
            if grid_values[r][c] == -1:
                mask = candidates[r][c]
                if count_bits(mask) == 1:
                    val = mask_to_values(mask)[0]
                    place_value(grid_values, candidates, r, c, val)
                    changed = True
    return changed


def apply_hidden_singles(grid_values, candidates):
    changed = False
    for r in range(SIZE):
        changed |= apply_hidden_singles_unit(grid_values, candidates,
                                            [(r, c) for c in range(SIZE)])
    for c in range(SIZE):
        changed |= apply_hidden_singles_unit(grid_values, candidates,
                                            [(r, c) for r in range(SIZE)])
    for br in range(0, SIZE, BOX):
        for bc in range(0, SIZE, BOX):
            unit = [(r, c) for r in range(br, br + BOX)
                    for c in range(bc, bc + BOX)]
            changed |= apply_hidden_singles_unit(grid_values, candidates, unit)
    return changed


def apply_hidden_singles_unit(grid_values, candidates, coords):
    changed = False
    positions = {val: [] for val in ALL_VALUES}
    for r, c in coords:
        if grid_values[r][c] != -1:
            continue
        for val in mask_to_values(candidates[r][c]):
            positions[val].append((r, c))
    for val, cells in positions.items():
        if len(cells) == 1:
            r, c = cells[0]
            place_value(grid_values, candidates, r, c, val)
            changed = True
    return changed


def apply_pointing_pairs(grid_values, candidates):
    changed = False
    for br in range(0, SIZE, BOX):
        for bc in range(0, SIZE, BOX):
            box_cells = [(r, c) for r in range(br, br + BOX)
                         for c in range(bc, bc + BOX)]
            for val in ALL_VALUES:
                rows = set()
                cols = set()
                cells = []
                for r, c in box_cells:
                    if grid_values[r][c] == -1 and (candidates[r][c] & (1 << val)):
                        rows.add(r)
                        cols.add(c)
                        cells.append((r, c))
                if not cells:
                    continue
                if len(rows) == 1:
                    row = next(iter(rows))
                    for c in range(SIZE):
                        if c < bc or c >= bc + BOX:
                            if grid_values[row][c] == -1 and (candidates[row][c] & (1 << val)):
                                candidates[row][c] &= ~(1 << val)
                                changed = True
                if len(cols) == 1:
                    col = next(iter(cols))
                    for r in range(SIZE):
                        if r < br or r >= br + BOX:
                            if grid_values[r][col] == -1 and (candidates[r][col] & (1 << val)):
                                candidates[r][col] &= ~(1 << val)
                                changed = True
    return changed


def apply_naked_pairs(grid_values, candidates):
    return apply_naked_subsets(grid_values, candidates, 2)


def apply_naked_subsets(grid_values, candidates, subset_size):
    changed = False
    for coords in all_units():
        cells = [(r, c) for r, c in coords
                 if grid_values[r][c] == -1 and 2 <= count_bits(candidates[r][c]) <= subset_size]
        for combo in itertools.combinations(cells, subset_size):
            union_mask = 0
            for r, c in combo:
                union_mask |= candidates[r][c]
            if count_bits(union_mask) != subset_size:
                continue
            for r, c in coords:
                if (r, c) in combo or grid_values[r][c] != -1:
                    continue
                if candidates[r][c] & union_mask:
                    candidates[r][c] &= ~union_mask
                    changed = True
    return changed


def apply_hidden_subsets(grid_values, candidates, subset_size):
    changed = False
    for coords in all_units():
        positions = {val: [] for val in ALL_VALUES}
        for r, c in coords:
            if grid_values[r][c] != -1:
                continue
            for val in mask_to_values(candidates[r][c]):
                positions[val].append((r, c))
        values = [val for val in ALL_VALUES if positions[val]]
        for combo in itertools.combinations(values, subset_size):
            cells = set()
            for val in combo:
                cells.update(positions[val])
            if len(cells) != subset_size:
                continue
            mask = 0
            for val in combo:
                mask |= value_to_mask(val)
            for r, c in cells:
                new_mask = candidates[r][c] & mask
                if new_mask != candidates[r][c]:
                    candidates[r][c] = new_mask
                    changed = True
    return changed


def apply_claiming(grid_values, candidates):
    changed = False
    for r in range(SIZE):
        for val in ALL_VALUES:
            val_mask = 1 << val
            cols = [c for c in range(SIZE)
                    if grid_values[r][c] == -1 and candidates[r][c] & val_mask]
            if not cols:
                continue
            box_c = cols[0] // BOX
            if all(c // BOX == box_c for c in cols):
                box_r = r // BOX
                for rr in range(box_r * BOX, box_r * BOX + BOX):
                    for cc in range(box_c * BOX, box_c * BOX + BOX):
                        if rr == r or grid_values[rr][cc] != -1:
                            continue
                        if candidates[rr][cc] & val_mask:
                            candidates[rr][cc] &= ~val_mask
                            changed = True
    for c in range(SIZE):
        for val in ALL_VALUES:
            val_mask = 1 << val
            rows = [r for r in range(SIZE)
                    if grid_values[r][c] == -1 and candidates[r][c] & val_mask]
            if not rows:
                continue
            box_r = rows[0] // BOX
            if all(r // BOX == box_r for r in rows):
                box_c = c // BOX
                for rr in range(box_r * BOX, box_r * BOX + BOX):
                    for cc in range(box_c * BOX, box_c * BOX + BOX):
                        if cc == c or grid_values[rr][cc] != -1:
                            continue
                        if candidates[rr][cc] & val_mask:
                            candidates[rr][cc] &= ~val_mask
                            changed = True
    return changed


def apply_x_wing(grid_values, candidates):
    changed = False
    for val in ALL_VALUES:
        val_mask = 1 << val
        rows_with_cols = {}
        for r in range(SIZE):
            cols = [c for c in range(SIZE)
                    if grid_values[r][c] == -1 and candidates[r][c] & val_mask]
            if len(cols) == 2:
                rows_with_cols[r] = tuple(cols)
        rows = list(rows_with_cols.items())
        for i in range(len(rows)):
            r1, cols1 = rows[i]
            for j in range(i + 1, len(rows)):
                r2, cols2 = rows[j]
                if cols1 == cols2:
                    c1, c2 = cols1
                    for r in range(SIZE):
                        if r != r1 and r != r2:
                            if grid_values[r][c1] == -1 and (candidates[r][c1] & val_mask):
                                candidates[r][c1] &= ~val_mask
                                changed = True
                            if grid_values[r][c2] == -1 and (candidates[r][c2] & val_mask):
                                candidates[r][c2] &= ~val_mask
                                changed = True
        cols_with_rows = {}
        for c in range(SIZE):
            rows = [r for r in range(SIZE)
                    if grid_values[r][c] == -1 and candidates[r][c] & val_mask]
            if len(rows) == 2:
                cols_with_rows[c] = tuple(rows)
        cols = list(cols_with_rows.items())
        for i in range(len(cols)):
            c1, rows1 = cols[i]
            for j in range(i + 1, len(cols)):
                c2, rows2 = cols[j]
                if rows1 == rows2:
                    r1, r2 = rows1
                    for c in range(SIZE):
                        if c != c1 and c != c2:
                            if grid_values[r1][c] == -1 and (candidates[r1][c] & val_mask):
                                candidates[r1][c] &= ~val_mask
                                changed = True
                            if grid_values[r2][c] == -1 and (candidates[r2][c] & val_mask):
                                candidates[r2][c] &= ~val_mask
                                changed = True
    return changed


def apply_xy_wing(grid_values, candidates):
    changed = False
    bivalue_cells = []
    for r in range(SIZE):
        for c in range(SIZE):
            if grid_values[r][c] == -1 and count_bits(candidates[r][c]) == 2:
                bivalue_cells.append((r, c))
    for pr, pc in bivalue_cells:
        pivot_vals = mask_to_values(candidates[pr][pc])
        if len(pivot_vals) != 2:
            continue
        a, b = pivot_vals
        for wr, wc in PEERS[pr][pc]:
            if grid_values[wr][wc] != -1:
                continue
            mask = candidates[wr][wc]
            if count_bits(mask) != 2:
                continue
            wing_vals = mask_to_values(mask)
            if len(wing_vals) != 2:
                continue
            if a in wing_vals and b not in wing_vals:
                c = wing_vals[0] if wing_vals[1] == a else wing_vals[1]
                if c == b:
                    continue
                for wr2, wc2 in PEERS[pr][pc]:
                    if (wr2, wc2) == (wr, wc) or grid_values[wr2][wc2] != -1:
                        continue
                    mask2 = candidates[wr2][wc2]
                    if count_bits(mask2) != 2:
                        continue
                    wing2_vals = mask_to_values(mask2)
                    if len(wing2_vals) != 2:
                        continue
                    if b in wing2_vals and a not in wing2_vals and c in wing2_vals:
                        for tr, tc in PEERS[wr][wc].intersection(PEERS[wr2][wc2]):
                            if grid_values[tr][tc] == -1 and (candidates[tr][tc] & (1 << c)):
                                candidates[tr][tc] &= ~(1 << c)
                                changed = True
    return changed


def apply_swordfish(grid_values, candidates):
    changed = False
    for val in ALL_VALUES:
        val_mask = 1 << val
        row_map = {}
        for r in range(SIZE):
            cols = [c for c in range(SIZE)
                    if grid_values[r][c] == -1 and candidates[r][c] & val_mask]
            if 2 <= len(cols) <= 3:
                row_map[r] = tuple(cols)
        rows = list(row_map.items())
        for i in range(len(rows)):
            r1, cols1 = rows[i]
            for j in range(i + 1, len(rows)):
                r2, cols2 = rows[j]
                for k in range(j + 1, len(rows)):
                    r3, cols3 = rows[k]
                    cols = sorted(set(cols1 + cols2 + cols3))
                    if len(cols) == 3:
                        for r in range(SIZE):
                            if r not in (r1, r2, r3):
                                for c in cols:
                                    if grid_values[r][c] == -1 and (candidates[r][c] & val_mask):
                                        candidates[r][c] &= ~val_mask
                                        changed = True
        col_map = {}
        for c in range(SIZE):
            rows = [r for r in range(SIZE)
                    if grid_values[r][c] == -1 and candidates[r][c] & val_mask]
            if 2 <= len(rows) <= 3:
                col_map[c] = tuple(rows)
        cols = list(col_map.items())
        for i in range(len(cols)):
            c1, rows1 = cols[i]
            for j in range(i + 1, len(cols)):
                c2, rows2 = cols[j]
                for k in range(j + 1, len(cols)):
                    c3, rows3 = cols[k]
                    rows_union = sorted(set(rows1 + rows2 + rows3))
                    if len(rows_union) == 3:
                        for c in range(SIZE):
                            if c not in (c1, c2, c3):
                                for r in rows_union:
                                    if grid_values[r][c] == -1 and (candidates[r][c] & val_mask):
                                        candidates[r][c] &= ~val_mask
                                        changed = True
    return changed


def apply_fish(grid_values, candidates, size):
    changed = False
    for val in ALL_VALUES:
        val_mask = 1 << val
        row_map = {}
        for r in range(SIZE):
            cols = [c for c in range(SIZE)
                    if grid_values[r][c] == -1 and candidates[r][c] & val_mask]
            if 2 <= len(cols) <= size:
                row_map[r] = tuple(cols)
        rows = list(row_map.items())
        for combo in itertools.combinations(rows, size):
            rows_sel = [item[0] for item in combo]
            cols_union = sorted(set(col for _, cols in combo for col in cols))
            if len(cols_union) != size:
                continue
            for r in range(SIZE):
                if r in rows_sel:
                    continue
                for c in cols_union:
                    if grid_values[r][c] == -1 and (candidates[r][c] & val_mask):
                        candidates[r][c] &= ~val_mask
                        changed = True
        col_map = {}
        for c in range(SIZE):
            rows = [r for r in range(SIZE)
                    if grid_values[r][c] == -1 and candidates[r][c] & val_mask]
            if 2 <= len(rows) <= size:
                col_map[c] = tuple(rows)
        cols = list(col_map.items())
        for combo in itertools.combinations(cols, size):
            cols_sel = [item[0] for item in combo]
            rows_union = sorted(set(row for _, rows in combo for row in rows))
            if len(rows_union) != size:
                continue
            for c in range(SIZE):
                if c in cols_sel:
                    continue
                for r in rows_union:
                    if grid_values[r][c] == -1 and (candidates[r][c] & val_mask):
                        candidates[r][c] &= ~val_mask
                        changed = True
    return changed


def build_strong_links(grid_values, candidates, val):
    val_mask = 1 << val
    links = {}
    for coords in all_units():
        cells = [(r, c) for r, c in coords
                 if grid_values[r][c] == -1 and (candidates[r][c] & val_mask)]
        if len(cells) == 2:
            a, b = cells
            links.setdefault(a, set()).add(b)
            links.setdefault(b, set()).add(a)
    return links


def apply_simple_coloring(grid_values, candidates):
    changed = False
    for val in ALL_VALUES:
        val_mask = 1 << val
        links = build_strong_links(grid_values, candidates, val)
        colored = {}
        components = []
        for node in links:
            if node in colored:
                continue
            stack = [(node, 0)]
            colored[node] = 0
            component = set([node])
            while stack:
                cell, color = stack.pop()
                for neighbor in links.get(cell, []):
                    if neighbor in colored:
                        continue
                    colored[neighbor] = 1 - color
                    component.add(neighbor)
                    stack.append((neighbor, 1 - color))
            components.append(component)
        for component in components:
            color_sets = {0: set(), 1: set()}
            for node in component:
                color_sets[colored[node]].add(node)
            for color in (0, 1):
                nodes = list(color_sets[color])
                contradiction = False
                for i in range(len(nodes)):
                    for j in range(i + 1, len(nodes)):
                        if nodes[j] in PEERS[nodes[i][0]][nodes[i][1]]:
                            contradiction = True
                            break
                    if contradiction:
                        break
                if contradiction:
                    for r, c in color_sets[color]:
                        if grid_values[r][c] == -1 and (candidates[r][c] & val_mask):
                            candidates[r][c] &= ~val_mask
                            changed = True
            for r in range(SIZE):
                for c in range(SIZE):
                    if grid_values[r][c] != -1 or not (candidates[r][c] & val_mask):
                        continue
                    sees_color = set()
                    for pr, pc in PEERS[r][c]:
                        if (pr, pc) in colored and (pr, pc) in component:
                            sees_color.add(colored[(pr, pc)])
                    if len(sees_color) == 2:
                        candidates[r][c] &= ~val_mask
                        changed = True
    return changed


def apply_xy_chain(grid_values, candidates, max_depth=8):
    changed = False
    bivalue_cells = []
    candidate_cells = {val: [] for val in ALL_VALUES}
    for r in range(SIZE):
        for c in range(SIZE):
            if grid_values[r][c] == -1 and count_bits(candidates[r][c]) == 2:
                vals = mask_to_values(candidates[r][c])
                bivalue_cells.append((r, c, vals))
                for val in vals:
                    candidate_cells[val].append((r, c))
    for r, c, vals in bivalue_cells:
        for start_val in vals:
            other_val = vals[0] if vals[1] == start_val else vals[1]
            stack = [((r, c), other_val, [((r, c), start_val)])]
            while stack:
                cell, link_val, path = stack.pop()
                if len(path) > max_depth:
                    continue
                for nr, nc in candidate_cells[link_val]:
                    if (nr, nc) == cell or (nr, nc) not in PEERS[cell[0]][cell[1]]:
                        continue
                    if any(p[0] == (nr, nc) for p in path):
                        continue
                    if count_bits(candidates[nr][nc]) != 2:
                        continue
                    n_vals = mask_to_values(candidates[nr][nc])
                    if link_val not in n_vals:
                        continue
                    next_val = n_vals[0] if n_vals[1] == link_val else n_vals[1]
                    new_path = path + [((nr, nc), link_val)]
                    if next_val == start_val and (nr, nc) in PEERS[r][c]:
                        for pr, pc in PEERS[r][c].intersection(PEERS[nr][nc]):
                            if grid_values[pr][pc] == -1 and (candidates[pr][pc] & (1 << start_val)):
                                candidates[pr][pc] &= ~(1 << start_val)
                                changed = True
                    if len(new_path) < max_depth:
                        stack.append(((nr, nc), next_val, new_path))
    return changed


def apply_unique_rectangles(grid_values, candidates):
    changed = False
    for r1 in range(SIZE - 1):
        for r2 in range(r1 + 1, SIZE):
            for c1 in range(SIZE - 1):
                for c2 in range(c1 + 1, SIZE):
                    cells = [(r1, c1), (r1, c2), (r2, c1), (r2, c2)]
                    boxes = {(r // BOX, c // BOX) for r, c in cells}
                    if len(boxes) != 2:
                        continue
                    masks = []
                    for r, c in cells:
                        if grid_values[r][c] != -1:
                            masks = []
                            break
                        masks.append(candidates[r][c])
                    if not masks:
                        continue
                    pair_mask = masks[0] & masks[1] & masks[2] & masks[3]
                    if count_bits(pair_mask) != 2:
                        continue
                    exact = [m == pair_mask for m in masks]
                    if exact.count(True) != 3:
                        continue
                    for idx, is_exact in enumerate(exact):
                        if not is_exact:
                            r, c = cells[idx]
                            new_mask = candidates[r][c] & ~pair_mask
                            if new_mask != candidates[r][c]:
                                candidates[r][c] = new_mask
                                changed = True
    return changed


def all_units():
    units = []
    for r in range(SIZE):
        units.append([(r, c) for c in range(SIZE)])
    for c in range(SIZE):
        units.append([(r, c) for r in range(SIZE)])
    for br in range(0, SIZE, BOX):
        for bc in range(0, SIZE, BOX):
            units.append([(r, c) for r in range(br, br + BOX)
                          for c in range(bc, bc + BOX)])
    return units


def is_solved(grid_values):
    for r in range(SIZE):
        for c in range(SIZE):
            if grid_values[r][c] == -1:
                return False
    return validate_grid(grid_values)


def apply_logic(grid_values, candidates):
    while True:
        progressed = False
        for rule in (
            apply_naked_singles,
            apply_hidden_singles,
            apply_naked_pairs,
            lambda g, c: apply_hidden_subsets(g, c, 2),
            lambda g, c: apply_naked_subsets(g, c, 3),
            lambda g, c: apply_hidden_subsets(g, c, 3),
            lambda g, c: apply_naked_subsets(g, c, 4),
            lambda g, c: apply_hidden_subsets(g, c, 4),
            apply_pointing_pairs,
            apply_claiming,
            apply_x_wing,
            apply_swordfish,
            lambda g, c: apply_fish(g, c, 4),
            apply_xy_wing,
            apply_xy_chain,
            apply_simple_coloring,
            apply_unique_rectangles,
        ):
            if rule(grid_values, candidates):
                progressed = True
                break
        if progressed:
            for r in range(SIZE):
                for c in range(SIZE):
                    if grid_values[r][c] == -1 and candidates[r][c] == 0:
                        return False
            continue
        break
    return True


def solve_grid(grid_values):
    if not validate_grid(grid_values):
        return None
    candidates = build_candidates(grid_values)
    if not apply_logic(grid_values, candidates):
        return None
    if is_solved(grid_values):
        return grid_values
    return None


def find_most_constrained_cell(grid_values, candidates):
    best = None
    best_count = SIZE + 1
    for r in range(SIZE):
        for c in range(SIZE):
            if grid_values[r][c] == -1:
                count = count_bits(candidates[r][c])
                if count < best_count:
                    best_count = count
                    best = (r, c)
    return best


def copy_grid(grid_values):
    return [row[:] for row in grid_values]


def copy_candidates(candidates):
    return [row[:] for row in candidates]


def count_solutions(grid_values, limit=2):
    if not validate_grid(grid_values):
        return 0
    candidates = build_candidates(grid_values)
    if not apply_logic(grid_values, candidates):
        return 0
    if is_solved(grid_values):
        return 1

    cell = find_most_constrained_cell(grid_values, candidates)
    if cell is None:
        return 0
    r, c = cell
    options = mask_to_values(candidates[r][c])
    total = 0
    for val in options:
        new_grid = copy_grid(grid_values)
        new_candidates = copy_candidates(candidates)
        place_value(new_grid, new_candidates, r, c, val)
        if not apply_logic(new_grid, new_candidates):
            continue
        total += count_solutions(new_grid, limit=limit)
        if total >= limit:
            return total
    return total


def has_unique_solution(grid_values):
    return count_solutions(copy_grid(grid_values), limit=2) == 1


def matches_expected_solution(grid_values, expected):
    solved = solve_grid(copy_grid(grid_values))
    return solved == expected


def remove_cells_with_uniqueness(grid_values):
    for r in range(SIZE):
        for c in range(r, SIZE):
            if grid_values[r][c] == -1:
                continue
            if r != c and grid_values[c][r] == -1:
                continue
            saved = grid_values[r][c]
            saved_mirror = grid_values[c][r]
            grid_values[r][c] = -1
            if r != c:
                grid_values[c][r] = -1
            if not has_unique_solution(grid_values):
                grid_values[r][c] = saved
                if r != c:
                    grid_values[c][r] = saved_mirror
                continue
            if not matches_expected_solution(grid_values, expected_solution):
                grid_values[r][c] = saved
                if r != c:
                    grid_values[c][r] = saved_mirror
                continue
            else:
                pretty_print(grid_values)
    return grid_values


def pretty_print(grid_values):
    def cell_char(val):
        if val == -1:
            return "  "
        return format(val, "X").rjust(2, " ")

    def horizontal_line(is_box):
        h = "=" if is_box else "-"
        line = []
        line.append("#")
        for c in range(SIZE):
            line.append(h * 2)
            boundary = "#" if (c + 1) % BOX == 0 else "+"
            line.append(boundary)
        return "".join(line)

    for r in range(SIZE):
        print(horizontal_line(r % BOX == 0))
        row = []
        row.append("#")
        for c in range(SIZE):
            row.append(cell_char(grid_values[r][c]))
            row.append("#" if (c + 1) % BOX == 0 else "|")
        print("".join(row))
    print(horizontal_line(True))
    print("")


if __name__ == "__main__":
    puzzle = remove_cells_with_uniqueness([row[:] for row in grid])
    pretty_print(puzzle)
