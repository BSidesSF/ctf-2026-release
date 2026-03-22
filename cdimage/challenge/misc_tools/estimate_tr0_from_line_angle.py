#!/usr/bin/env python3
"""Estimate tr0 from spoke line angles with fixed dtr.

Uses fiducial CSV rows: ring_frac,angle_deg,x,y
and averages each spoke's 3 points into one measured spoke angle.

Assumes dtr is already calibrated and held fixed.
"""

from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np


def wrap_pi(a: float) -> float:
    return (a + math.pi) % (2.0 * math.pi) - math.pi


def circ_mean(angles: List[float]) -> float:
    s = sum(math.sin(a) for a in angles)
    c = sum(math.cos(a) for a in angles)
    return math.atan2(s, c)


def parse_points(path: Path) -> List[Tuple[float, float, float, float]]:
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
                ad = float(row[1].strip())
                x = float(row[2].strip())
                y = float(row[3].strip())
            except (ValueError, IndexError):
                continue
            out.append((rf, ad, x, y))
    if not out:
        raise ValueError("no valid points in CSV")
    return out


def turn_from_radius(tr0: float, dtr: float, r0: float, radius: float) -> float:
    dr = dtr * r0 / tr0
    if dr <= 0:
        raise ValueError("invalid dr")
    return max(0.0, (radius - r0) / dr)


def bytes_before_turn(tr0: float, dtr: float, turn: float) -> float:
    return tr0 * turn + 0.5 * dtr * turn * (turn - 1.0)


def solve_turn_from_bytes(tr0: float, dtr: float, b: float) -> float:
    a = 0.5 * dtr
    bb = tr0 - 0.5 * dtr
    c = -b
    disc = bb * bb - 4.0 * a * c
    if disc < 0:
        disc = 0.0
    return (-bb + math.sqrt(disc)) / (2.0 * a)


def nominal_byte_indices(
    points: List[Tuple[float, float, float, float]],
    gen_tr0: float,
    gen_dtr: float,
    r0_mm: float,
    outer_mm: float,
) -> List[Tuple[float, float, float]]:
    # returns (angle_deg, byte_idx, theta_nom)
    span = outer_mm - r0_mm
    out = []
    for rf, ad, _x, _y in points:
        r_nom = r0_mm + span * rf
        turn = turn_from_radius(gen_tr0, gen_dtr, r0_mm, r_nom)
        t0 = math.floor(turn)
        tr_turn = gen_tr0 + gen_dtr * t0
        b0 = bytes_before_turn(gen_tr0, gen_dtr, t0)
        theta_nom = math.radians(ad)
        frac = (theta_nom % (2.0 * math.pi)) / (2.0 * math.pi)
        b = b0 + frac * tr_turn
        out.append((ad, b, theta_nom))
    return out


def predicted_theta_from_byte(b: float, tr0: float, dtr: float) -> float:
    t = solve_turn_from_bytes(tr0, dtr, b)
    t0 = math.floor(t)
    tr_turn = tr0 + dtr * t0
    b0 = bytes_before_turn(tr0, dtr, t0)
    frac = (b - b0) / tr_turn if tr_turn > 0 else 0.0
    frac = frac % 1.0
    return frac * 2.0 * math.pi


def build_spoke_means(
    points: List[Tuple[float, float, float, float]],
    cx: float,
    cy: float,
    image_y_down: bool,
) -> Dict[float, float]:
    by_angle: Dict[float, List[float]] = {}
    for _rf, ad, x, y in points:
        dy = y - cy
        # Image coordinates usually have +Y downward; convert to math coords (+Y upward).
        if image_y_down:
            dy = -dy
        th = math.atan2(dy, x - cx)
        by_angle.setdefault(ad, []).append(th)
    means = {ad: circ_mean(v) for ad, v in by_angle.items()}
    return means


def score_tr0(
    tr0: float,
    fixed_dtr: float,
    spoke_meas: Dict[float, float],
    nom_bytes: List[Tuple[float, float, float]],
) -> Tuple[float, float]:
    pred_by_angle: Dict[float, List[float]] = {}
    for ad, b, _ in nom_bytes:
        pred_by_angle.setdefault(ad, []).append(predicted_theta_from_byte(b, tr0, fixed_dtr))
    pred_means = {ad: circ_mean(v) for ad, v in pred_by_angle.items() if ad in spoke_meas}

    diffs = [wrap_pi(spoke_meas[ad] - pred_means[ad]) for ad in pred_means]
    if not diffs:
        return 1e9, 0.0
    phi = circ_mean(diffs)
    loss = sum(wrap_pi(spoke_meas[ad] - (pred_means[ad] + phi)) ** 2 for ad in pred_means) / len(pred_means)
    return loss, phi


def fit_tr0(
    tr0_init: float,
    tr0_rel_range: float,
    fixed_dtr: float,
    spoke_meas: Dict[float, float],
    nom_bytes: List[Tuple[float, float, float]],
) -> Tuple[float, float, float]:
    lo = tr0_init * (1.0 - tr0_rel_range)
    hi = tr0_init * (1.0 + tr0_rel_range)
    best_tr0 = tr0_init
    best_phi = 0.0
    best_loss = 1e18
    for _ in range(8):
        for tr0 in np.linspace(lo, hi, 161):
            loss, phi = score_tr0(float(tr0), fixed_dtr, spoke_meas, nom_bytes)
            if loss < best_loss:
                best_loss = loss
                best_tr0 = float(tr0)
                best_phi = phi
        width = (hi - lo) * 0.2
        lo = best_tr0 - width
        hi = best_tr0 + width
    return best_tr0, best_phi, best_loss


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Estimate tr0 from spoke angles with fixed dtr")
    p.add_argument("points_csv", type=Path, help="CSV with rows: ring_frac,angle_deg,x,y")
    p.add_argument("--center-x", type=float, required=True, help="Measured center x")
    p.add_argument("--center-y", type=float, required=True, help="Measured center y")
    p.add_argument("--gen-tr0", type=float, required=True, help="tr0 used to generate calibration track")
    p.add_argument("--gen-dtr", type=float, required=True, help="dtr used to generate calibration track")
    p.add_argument("--fixed-dtr", type=float, required=True, help="dtr held fixed during tr0 estimation")
    p.add_argument("--tr0-rel-range", type=float, default=0.03, help="relative search window around gen-tr0")
    p.add_argument("--r0-mm", type=float, default=24.5, help="inner writable radius model in mm")
    p.add_argument("--outer-mm", type=float, default=57.5, help="outer radius model in mm")
    p.add_argument(
        "--image-y-up",
        action="store_true",
        help="Use this if your coordinates already have +Y upward (default assumes +Y downward image coords)",
    )
    return p


def main() -> None:
    args = build_parser().parse_args()

    pts = parse_points(args.points_csv)
    spoke_meas = build_spoke_means(pts, args.center_x, args.center_y, image_y_down=not args.image_y_up)
    nom_bytes = nominal_byte_indices(pts, args.gen_tr0, args.gen_dtr, args.r0_mm, args.outer_mm)

    tr0, phi, loss = fit_tr0(
        tr0_init=args.gen_tr0,
        tr0_rel_range=args.tr0_rel_range,
        fixed_dtr=args.fixed_dtr,
        spoke_meas=spoke_meas,
        nom_bytes=nom_bytes,
    )

    print(f"spokes used: {len(spoke_meas)}")
    print(f"estimated tr0: {tr0:.10f}")
    print(f"fixed dtr: {args.fixed_dtr:.10f}")
    print(f"estimated global angle offset (deg): {math.degrees(phi):.6f}")
    print(f"fit loss: {loss:.10e}")


if __name__ == "__main__":
    main()
