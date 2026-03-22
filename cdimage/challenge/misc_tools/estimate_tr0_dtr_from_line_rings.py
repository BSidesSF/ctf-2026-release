#!/usr/bin/env python3
"""Estimate tr0 and dtr from one radial line + 5 ring intersections.

CSV format (header optional):
ring_frac,x,y

Provide 6 rows total:
- one anchor row with ring_frac=0.0 (line at r_min)
- five rows for the ring fractions used during generation.

This solver uses angular drift relative to anchor to fit tr0/dtr.
"""

from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path
from typing import List, Tuple

import numpy as np


def wrap_pi(a: float) -> float:
    return (a + math.pi) % (2.0 * math.pi) - math.pi


def bytes_before_turn(tr0: float, dtr: float, turn: float) -> float:
    return tr0 * turn + 0.5 * dtr * turn * (turn - 1.0)


def turn_from_radius(tr0: float, dtr: float, r0: float, radius: float) -> float:
    dr = dtr * r0 / tr0
    if dr <= 0:
        raise ValueError("invalid dr")
    return max(0.0, (radius - r0) / dr)


def solve_turn_from_bytes(tr0: float, dtr: float, b: float) -> float:
    a = 0.5 * dtr
    bb = tr0 - 0.5 * dtr
    c = -b
    disc = bb * bb - 4.0 * a * c
    if disc < 0:
        disc = 0.0
    return (-bb + math.sqrt(disc)) / (2.0 * a)


def parse_points(path: Path) -> List[Tuple[float, float, float]]:
    out = []
    with path.open("r", encoding="utf-8") as f:
        r = csv.reader(f)
        for row in r:
            if not row:
                continue
            if row[0].strip().startswith("#"):
                continue
            try:
                rf = float(row[0].strip())
                x = float(row[1].strip())
                y = float(row[2].strip())
            except (ValueError, IndexError):
                continue
            out.append((rf, x, y))
    if len(out) < 3:
        raise ValueError("need at least 3 points")
    return out


def theta_from_xy(x: float, y: float, cx: float, cy: float, image_y_down: bool) -> float:
    dy = y - cy
    if image_y_down:
        dy = -dy
    return math.atan2(dy, x - cx)


def nominal_bytes_for_fracs(
    fracs: List[float],
    line_angle_deg: float,
    gen_tr0: float,
    gen_dtr: float,
    r0_mm: float,
    outer_mm: float,
) -> List[float]:
    span = outer_mm - r0_mm
    th = math.radians(line_angle_deg)
    frac_turn = (th % (2.0 * math.pi)) / (2.0 * math.pi)
    out = []
    for rf in fracs:
        r = r0_mm + span * rf
        turn = turn_from_radius(gen_tr0, gen_dtr, r0_mm, r)
        t0 = math.floor(turn)
        tr_turn = gen_tr0 + gen_dtr * t0
        b0 = bytes_before_turn(gen_tr0, gen_dtr, t0)
        out.append(b0 + frac_turn * tr_turn)
    return out


def predicted_theta_from_byte(b: float, tr0: float, dtr: float) -> float:
    t = solve_turn_from_bytes(tr0, dtr, b)
    t0 = math.floor(t)
    tr_turn = tr0 + dtr * t0
    b0 = bytes_before_turn(tr0, dtr, t0)
    f = (b - b0) / tr_turn if tr_turn > 0 else 0.0
    return (f % 1.0) * (2.0 * math.pi)


def score(
    tr0: float,
    dtr: float,
    b_all: List[float],
    dtheta_meas: List[float],
) -> float:
    th_anchor = predicted_theta_from_byte(b_all[0], tr0, dtr)
    pred = [wrap_pi(predicted_theta_from_byte(b, tr0, dtr) - th_anchor) for b in b_all[1:]]
    return sum((wrap_pi(p - m)) ** 2 for p, m in zip(pred, dtheta_meas)) / len(dtheta_meas)


def fit(
    tr0_init: float,
    dtr_init: float,
    tr0_rel_range: float,
    dtr_rel_range: float,
    b_all: List[float],
    dtheta_meas: List[float],
) -> Tuple[float, float, float]:
    t_lo = tr0_init * (1.0 - tr0_rel_range)
    t_hi = tr0_init * (1.0 + tr0_rel_range)
    d_lo = dtr_init * (1.0 - dtr_rel_range)
    d_hi = dtr_init * (1.0 + dtr_rel_range)

    best_t = tr0_init
    best_d = dtr_init
    best_s = 1e18

    for _ in range(7):
        t_grid = np.linspace(t_lo, t_hi, 71)
        d_grid = np.linspace(d_lo, d_hi, 71)
        for t in t_grid:
            for d in d_grid:
                if t <= 0 or d <= 0:
                    continue
                s = score(float(t), float(d), b_all, dtheta_meas)
                if s < best_s:
                    best_s = s
                    best_t = float(t)
                    best_d = float(d)
        tw = (t_hi - t_lo) * 0.18
        dw = (d_hi - d_lo) * 0.18
        t_lo, t_hi = best_t - tw, best_t + tw
        d_lo, d_hi = best_d - dw, best_d + dw

    return best_t, best_d, best_s


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Estimate tr0+dtr from line+rings intersections")
    p.add_argument("points_csv", type=Path, help="CSV rows: ring_frac,x,y (include anchor ring_frac=0)")
    p.add_argument("--center-x", type=float, required=True)
    p.add_argument("--center-y", type=float, required=True)
    p.add_argument("--line-angle-deg", type=float, default=0.0, help="nominal line angle used for generation")
    p.add_argument("--gen-tr0", type=float, required=True)
    p.add_argument("--gen-dtr", type=float, required=True)
    p.add_argument("--tr0-rel-range", type=float, default=0.05)
    p.add_argument("--dtr-rel-range", type=float, default=0.05)
    p.add_argument("--r0-mm", type=float, default=24.5)
    p.add_argument("--outer-mm", type=float, default=57.5)
    p.add_argument("--image-y-up", action="store_true", help="set if your coordinates already use +Y up")
    return p


def main() -> None:
    args = build_parser().parse_args()
    pts = parse_points(args.points_csv)

    # sort by ring_frac so first is anchor
    pts = sorted(pts, key=lambda x: x[0])
    if abs(pts[0][0]) > 1e-6:
        raise SystemExit("first/lowest ring_frac must be 0.0 (anchor at r_min)")

    thetas = [
        theta_from_xy(x, y, args.center_x, args.center_y, image_y_down=not args.image_y_up)
        for _rf, x, y in pts
    ]
    dtheta_meas = [wrap_pi(t - thetas[0]) for t in thetas[1:]]

    fracs = [rf for rf, _x, _y in pts]
    b_all = nominal_bytes_for_fracs(
        fracs=fracs,
        line_angle_deg=args.line_angle_deg,
        gen_tr0=args.gen_tr0,
        gen_dtr=args.gen_dtr,
        r0_mm=args.r0_mm,
        outer_mm=args.outer_mm,
    )

    tr0, dtr, loss = fit(
        tr0_init=args.gen_tr0,
        dtr_init=args.gen_dtr,
        tr0_rel_range=args.tr0_rel_range,
        dtr_rel_range=args.dtr_rel_range,
        b_all=b_all,
        dtheta_meas=dtheta_meas,
    )

    print(f"points used: {len(pts)}")
    print(f"estimated tr0: {tr0:.10f}")
    print(f"estimated dtr: {dtr:.10f}")
    print(f"fit loss: {loss:.10e}")


if __name__ == "__main__":
    main()
