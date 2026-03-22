#!/usr/bin/env python3
"""Estimate true tr0,dtr from a 12-point fiducial calibration image.

Input CSV rows (header optional):
ring_frac,angle_deg,x,y

Where:
- ring_frac is one of the programmed fractions (e.g. 0.2,0.55,0.9)
- angle_deg is one of the programmed spoke angles (e.g. 0,90,180,270)
- x,y are measured pixel coordinates in the photo/scan

You also provide center/start/outer radii measured in the same image.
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


def radius_from_turn(tr0: float, dtr: float, r0: float, turn: float) -> float:
    dr = dtr * r0 / tr0
    return r0 + dr * turn


def bytes_before_turn(tr0: float, dtr: float, turn: float) -> float:
    # sum_{k=0}^{turn-1} (tr0 + k*dtr) generalized to real turn
    return tr0 * turn + 0.5 * dtr * turn * (turn - 1.0)


def turn_from_radius(tr0: float, dtr: float, r0: float, radius: float) -> float:
    dr = dtr * r0 / tr0
    if dr <= 0:
        raise ValueError("invalid dr from tr0,dtr")
    return max(0.0, (radius - r0) / dr)


def solve_turn_from_bytes(tr0: float, dtr: float, byte_idx: float) -> float:
    # Solve 0.5*dtr*t^2 + (tr0 - 0.5*dtr)t - byte_idx = 0
    a = 0.5 * dtr
    b = tr0 - 0.5 * dtr
    c = -byte_idx
    disc = b * b - 4.0 * a * c
    if disc < 0:
        disc = 0.0
    return (-b + math.sqrt(disc)) / (2.0 * a)


def parse_points(path: Path) -> List[Tuple[float, float, float, float]]:
    rows: List[Tuple[float, float, float, float]] = []
    with path.open("r", encoding="utf-8") as f:
        reader = csv.reader(f)
        for row in reader:
            if not row:
                continue
            if row[0].strip().startswith("#"):
                continue
            try:
                ring_frac = float(row[0].strip())
                angle_deg = float(row[1].strip())
                x = float(row[2].strip())
                y = float(row[3].strip())
            except (ValueError, IndexError):
                # Skip one header line if present.
                continue
            rows.append((ring_frac, angle_deg, x, y))
    if len(rows) == 0:
        raise ValueError("no valid points in CSV")
    return rows


def build_targets(
    points: List[Tuple[float, float, float, float]],
    cx: float,
    cy: float,
    r_start_px: float,
    r_outer_px: float,
) -> List[dict]:
    span_px = r_outer_px - r_start_px
    if span_px <= 0:
        raise ValueError("r_outer_px must be > r_start_px")
    out = []
    for ring_frac, angle_deg, x, y in points:
        dx = x - cx
        dy = y - cy
        r_px = math.hypot(dx, dy)
        u_meas = (r_px - r_start_px) / span_px
        theta_meas = math.atan2(dy, dx)
        out.append(
            {
                "ring_frac": ring_frac,
                "theta_nom": math.radians(angle_deg),
                "u_meas": u_meas,
                "theta_meas": theta_meas,
            }
        )
    return out


def build_targets_from_normalized(points: List[Tuple[float, float, float, float]]) -> List[dict]:
    out = []
    for ring_frac, angle_deg, u_meas, theta_meas in points:
        out.append(
            {
                "ring_frac": ring_frac,
                "theta_nom": math.radians(angle_deg),
                "u_meas": u_meas,
                "theta_meas": theta_meas,
            }
        )
    return out


def _normalize_points(pts: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    centroid = pts.mean(axis=0)
    centered = pts - centroid
    d = np.sqrt((centered[:, 0] ** 2 + centered[:, 1] ** 2).mean())
    s = 1.0 if d <= 1e-12 else math.sqrt(2.0) / d
    t = np.array([[s, 0.0, -s * centroid[0]], [0.0, s, -s * centroid[1]], [0.0, 0.0, 1.0]], dtype=float)
    pts_h = np.c_[pts, np.ones(len(pts))]
    pts_n = (t @ pts_h.T).T[:, :2]
    return pts_n, t


def compute_homography(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    if src.shape != dst.shape or src.shape[0] < 4:
        raise ValueError("need >=4 source/destination point pairs")
    src_n, ts = _normalize_points(src)
    dst_n, td = _normalize_points(dst)
    n = src.shape[0]
    a = np.zeros((2 * n, 9), dtype=float)
    for i, ((x, y), (u, v)) in enumerate(zip(src_n, dst_n)):
        a[2 * i] = [-x, -y, -1.0, 0.0, 0.0, 0.0, u * x, u * y, u]
        a[2 * i + 1] = [0.0, 0.0, 0.0, -x, -y, -1.0, v * x, v * y, v]
    _, _, vt = np.linalg.svd(a)
    h_n = vt[-1].reshape(3, 3)
    h = np.linalg.inv(td) @ h_n @ ts
    if abs(h[2, 2]) > 1e-12:
        h /= h[2, 2]
    return h


def rectify_points_with_homography(
    points: List[Tuple[float, float, float, float]]
) -> List[Tuple[float, float, float, float]]:
    # Nominal fiducial coordinates in normalized polar plane.
    src = []
    dst = []
    for ring_frac, angle_deg, x, y in points:
        th = math.radians(angle_deg)
        src.append([ring_frac * math.cos(th), ring_frac * math.sin(th)])
        dst.append([x, y])
    src_arr = np.array(src, dtype=float)
    dst_arr = np.array(dst, dtype=float)
    h = compute_homography(src_arr, dst_arr)
    h_inv = np.linalg.inv(h)

    rectified = []
    for ring_frac, angle_deg, x, y in points:
        p = np.array([x, y, 1.0], dtype=float)
        q = h_inv @ p
        if abs(q[2]) <= 1e-12:
            continue
        qx = q[0] / q[2]
        qy = q[1] / q[2]
        u = math.hypot(qx, qy)
        theta = math.atan2(qy, qx)
        rectified.append((ring_frac, angle_deg, u, theta))
    return rectified


def nominal_byte_indices(
    targets: List[dict],
    gen_tr0: float,
    gen_dtr: float,
    r0_mm: float,
    outer_mm: float,
) -> List[float]:
    out = []
    span = outer_mm - r0_mm
    for t in targets:
        r_nom = r0_mm + span * t["ring_frac"]
        turn = turn_from_radius(gen_tr0, gen_dtr, r0_mm, r_nom)
        t0 = math.floor(turn)
        tr_turn = gen_tr0 + gen_dtr * t0
        byte0 = bytes_before_turn(gen_tr0, gen_dtr, t0)
        frac = (t["theta_nom"] % (2.0 * math.pi)) / (2.0 * math.pi)
        b = byte0 + frac * tr_turn
        out.append(b)
    return out


def predict_from_params(
    byte_indices: List[float],
    tr0: float,
    dtr: float,
    byte_offset: float,
    r0_mm: float,
    outer_mm: float,
) -> List[Tuple[float, float]]:
    span = outer_mm - r0_mm
    out = []
    for b in byte_indices:
        bb = b + byte_offset
        if bb < 0:
            continue
        turn = solve_turn_from_bytes(tr0, dtr, bb)
        t0 = math.floor(turn)
        tr_turn = tr0 + dtr * t0
        b0 = bytes_before_turn(tr0, dtr, t0)
        frac = (bb - b0) / tr_turn if tr_turn > 0 else 0.0
        frac = frac % 1.0
        theta = frac * 2.0 * math.pi
        r = radius_from_turn(tr0, dtr, r0_mm, turn)
        u = (r - r0_mm) / span
        out.append((u, theta))
    return out


def score_params(
    tr0: float,
    dtr: float,
    phi: float,
    byte_offset: float,
    targets: List[dict],
    byte_indices: List[float],
    r0_mm: float,
    outer_mm: float,
    w_theta: float,
) -> float:
    preds = predict_from_params(byte_indices, tr0, dtr, byte_offset, r0_mm, outer_mm)
    if len(preds) != len(targets):
        return 1e9
    s = 0.0
    for t, (u_pred, th_pred) in zip(targets, preds):
        du = u_pred - t["u_meas"]
        dth = wrap_pi((th_pred + phi) - t["theta_meas"])
        # Scale angular error by measured radius fraction so center points don't dominate.
        rr = max(0.1, t["u_meas"])
        s += du * du + w_theta * (rr * dth) * (rr * dth)
    return s / len(targets)


def best_phi_for_preds(targets: List[dict], preds: List[Tuple[float, float]]) -> float:
    dphis = [wrap_pi(t["theta_meas"] - p[1]) for t, p in zip(targets, preds)]
    return math.atan2(sum(math.sin(x) for x in dphis), sum(math.cos(x) for x in dphis))


def fit_phi_offset_for_fixed_params(
    targets: List[dict],
    byte_indices: List[float],
    tr0: float,
    dtr: float,
    r0_mm: float,
    outer_mm: float,
    w_theta: float,
    offset_span_bytes: float,
    fixed_byte_offset: float | None = None,
) -> Tuple[float, float, float]:
    if fixed_byte_offset is not None:
        preds = predict_from_params(byte_indices, tr0, dtr, fixed_byte_offset, r0_mm, outer_mm)
        if len(preds) != len(targets):
            return 0.0, fixed_byte_offset, 1e9
        phi = best_phi_for_preds(targets, preds)
        sc = score_params(tr0, dtr, phi, fixed_byte_offset, targets, byte_indices, r0_mm, outer_mm, w_theta)
        return phi, fixed_byte_offset, sc

    best = 1e18
    best_phi = 0.0
    best_off = 0.0
    # Coarse-to-fine search over global byte offset.
    center = 0.0
    span = offset_span_bytes
    for _ in range(7):
        for off in np.linspace(center - span, center + span, 33):
            preds = predict_from_params(byte_indices, tr0, dtr, float(off), r0_mm, outer_mm)
            if len(preds) != len(targets):
                continue
            phi = best_phi_for_preds(targets, preds)
            sc = score_params(tr0, dtr, phi, float(off), targets, byte_indices, r0_mm, outer_mm, w_theta)
            if sc < best:
                best = sc
                best_phi = phi
                best_off = float(off)
                center = best_off
        span *= 0.35
    return best_phi, best_off, best


def fit_tr0_only(
    targets: List[dict],
    byte_indices: List[float],
    tr0_init: float,
    dtr_fixed: float,
    r0_mm: float,
    outer_mm: float,
    w_theta: float,
    tr0_rel_range: float,
    fixed_byte_offset: float | None = None,
) -> Tuple[float, float, float, float]:
    lo = tr0_init * (1.0 - tr0_rel_range)
    hi = tr0_init * (1.0 + tr0_rel_range)
    if lo <= 0:
        lo = tr0_init * 0.01
    best_tr0 = tr0_init
    best_phi = 0.0
    best_off = 0.0
    best_loss = 1e18
    off_span = tr0_init * 2.5
    for _ in range(8):
        for tr0 in np.linspace(lo, hi, 81):
            phi, off, loss = fit_phi_offset_for_fixed_params(
                targets=targets,
                byte_indices=byte_indices,
                tr0=float(tr0),
                dtr=dtr_fixed,
                r0_mm=r0_mm,
                outer_mm=outer_mm,
                w_theta=w_theta,
                offset_span_bytes=off_span,
                fixed_byte_offset=fixed_byte_offset,
            )
            if loss < best_loss:
                best_loss = loss
                best_tr0 = float(tr0)
                best_phi = phi
                best_off = off
        width = (hi - lo) * 0.2
        lo = best_tr0 - width
        hi = best_tr0 + width
        off_span *= 0.5
    return best_tr0, best_phi, best_off, best_loss


def fit_params(
    targets: List[dict],
    byte_indices: List[float],
    tr0_init: float,
    dtr_init: float,
    r0_mm: float,
    outer_mm: float,
    w_theta: float,
    tr0_rel_range: float,
    dtr_rel_range: float,
    fixed_byte_offset: float | None = None,
) -> Tuple[float, float, float, float, float]:
    # Estimate initial phi from nominal model.
    preds0 = predict_from_params(byte_indices, tr0_init, dtr_init, 0.0, r0_mm, outer_mm)
    dphis = [wrap_pi(t["theta_meas"] - p[1]) for t, p in zip(targets, preds0)]
    phi = math.atan2(sum(math.sin(x) for x in dphis), sum(math.cos(x) for x in dphis))

    tr0 = tr0_init
    dtr = dtr_init
    byte_offset = 0.0
    step_tr0 = max(1e-6, tr0_init * tr0_rel_range)
    step_dtr = max(1e-9, dtr_init * dtr_rel_range)
    step_off = max(64.0, tr0_init * 0.5)
    step_phi = math.radians(2.0)

    best = score_params(tr0, dtr, phi, byte_offset, targets, byte_indices, r0_mm, outer_mm, w_theta)

    # Coarse grid to avoid getting pinned near the initial guess.
    for a in np.linspace(1.0 - tr0_rel_range, 1.0 + tr0_rel_range, 9):
        for b in np.linspace(1.0 - dtr_rel_range, 1.0 + dtr_rel_range, 9):
            cand_tr0 = tr0_init * float(a)
            cand_dtr = dtr_init * float(b)
            if cand_tr0 <= 0 or cand_dtr <= 0:
                continue
            preds = predict_from_params(byte_indices, cand_tr0, cand_dtr, 0.0, r0_mm, outer_mm)
            dphis_c = [wrap_pi(t["theta_meas"] - p[1]) for t, p in zip(targets, preds)]
            cand_phi = math.atan2(sum(math.sin(x) for x in dphis_c), sum(math.cos(x) for x in dphis_c))
            if fixed_byte_offset is not None:
                off_candidates = (fixed_byte_offset,)
            else:
                off_candidates = tuple(off_mul * tr0_init for off_mul in (-2.0, -1.0, 0.0, 1.0, 2.0))
            for cand_off in off_candidates:
                sc = score_params(
                    cand_tr0, cand_dtr, cand_phi, cand_off, targets, byte_indices, r0_mm, outer_mm, w_theta
                )
                if sc < best:
                    best = sc
                    tr0, dtr, phi, byte_offset = cand_tr0, cand_dtr, cand_phi, cand_off

    for _ in range(80):
        improved = False
        step_set = [
            (step_tr0, 0.0, 0.0, 0.0),
            (-step_tr0, 0.0, 0.0, 0.0),
            (0.0, step_dtr, 0.0, 0.0),
            (0.0, -step_dtr, 0.0, 0.0),
            (0.0, 0.0, step_phi, 0.0),
            (0.0, 0.0, -step_phi, 0.0),
        ]
        if fixed_byte_offset is None:
            step_set.extend([(0.0, 0.0, 0.0, step_off), (0.0, 0.0, 0.0, -step_off)])
        for d_tr0, d_dtr, d_phi, d_off in step_set:
            cand_tr0 = tr0 + d_tr0
            cand_dtr = dtr + d_dtr
            cand_phi = phi + d_phi
            cand_off = fixed_byte_offset if fixed_byte_offset is not None else (byte_offset + d_off)
            if cand_tr0 <= 0 or cand_dtr <= 0:
                continue
            sc = score_params(
                cand_tr0, cand_dtr, cand_phi, cand_off, targets, byte_indices, r0_mm, outer_mm, w_theta
            )
            if sc < best:
                best = sc
                tr0, dtr, phi, byte_offset = cand_tr0, cand_dtr, cand_phi, cand_off
                improved = True
        if not improved:
            step_tr0 *= 0.5
            step_dtr *= 0.5
            step_phi *= 0.5
            if fixed_byte_offset is None:
                step_off *= 0.5
            if (
                step_tr0 < tr0_init * 1e-7
                and step_dtr < dtr_init * 1e-7
                and step_phi < math.radians(0.005)
                and (fixed_byte_offset is not None or step_off < 0.25)
            ):
                break

    return tr0, dtr, phi, byte_offset, best


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Estimate true tr0,dtr from 12 fiducials")
    p.add_argument("points_csv", type=Path, help="CSV with rows: ring_frac,angle_deg,x,y")
    p.add_argument("--center-x", type=float, help="Measured center x in pixels")
    p.add_argument("--center-y", type=float, help="Measured center y in pixels")
    p.add_argument("--r-start-px", type=float, help="Measured start radius in pixels")
    p.add_argument("--r-outer-px", type=float, help="Measured outer radius in pixels")
    p.add_argument("--gen-tr0", type=float, required=True, help="tr0 used when generating this calibration track")
    p.add_argument("--gen-dtr", type=float, required=True, help="dtr used when generating this calibration track")
    p.add_argument("--r0-mm", type=float, default=24.5, help="inner writable radius model in mm")
    p.add_argument("--outer-mm", type=float, default=57.5, help="outer radius model in mm")
    p.add_argument("--theta-weight", type=float, default=1.0, help="weight for angular error term")
    p.add_argument("--tr0-rel-range", type=float, default=0.01, help="relative search window around gen-tr0")
    p.add_argument("--dtr-rel-range", type=float, default=0.01, help="relative search window around gen-dtr")
    p.add_argument("--fixed-byte-offset", type=float, help="Fix global byte offset instead of fitting it")
    p.add_argument(
        "--solve-tr0-only",
        action="store_true",
        help="Fix dtr and solve only tr0 (recommended when dtr is already calibrated)",
    )
    p.add_argument("--fixed-dtr", type=float, help="dtr value to hold fixed for --solve-tr0-only")
    p.add_argument(
        "--perspective-correct",
        action="store_true",
        help="Apply homography-based perspective correction before fitting",
    )
    return p


def main() -> None:
    args = build_parser().parse_args()

    pts = parse_points(args.points_csv)
    if args.perspective_correct:
        rect_pts = rectify_points_with_homography(pts)
        targets = build_targets_from_normalized(rect_pts)
    else:
        if (
            args.center_x is None
            or args.center_y is None
            or args.r_start_px is None
            or args.r_outer_px is None
        ):
            raise SystemExit(
                "--center-x/--center-y/--r-start-px/--r-outer-px are required unless --perspective-correct is used"
            )
        targets = build_targets(pts, args.center_x, args.center_y, args.r_start_px, args.r_outer_px)
    byte_idx = nominal_byte_indices(targets, args.gen_tr0, args.gen_dtr, args.r0_mm, args.outer_mm)

    if args.solve_tr0_only:
        dtr_fixed = args.fixed_dtr if args.fixed_dtr is not None else args.gen_dtr
        tr0, phi, byte_offset, loss = fit_tr0_only(
            targets=targets,
            byte_indices=byte_idx,
            tr0_init=args.gen_tr0,
            dtr_fixed=dtr_fixed,
            r0_mm=args.r0_mm,
            outer_mm=args.outer_mm,
            w_theta=args.theta_weight,
            tr0_rel_range=args.tr0_rel_range,
            fixed_byte_offset=args.fixed_byte_offset,
        )
        dtr = dtr_fixed
    else:
        tr0, dtr, phi, byte_offset, loss = fit_params(
            targets=targets,
            byte_indices=byte_idx,
            tr0_init=args.gen_tr0,
            dtr_init=args.gen_dtr,
            r0_mm=args.r0_mm,
            outer_mm=args.outer_mm,
            w_theta=args.theta_weight,
            tr0_rel_range=args.tr0_rel_range,
            dtr_rel_range=args.dtr_rel_range,
            fixed_byte_offset=args.fixed_byte_offset,
        )

    print(f"points: {len(targets)}")
    print(f"estimated tr0: {tr0:.10f}")
    print(f"estimated dtr: {dtr:.10f}")
    print(f"estimated global angle offset (deg): {math.degrees(phi):.6f}")
    print(f"estimated global byte offset: {byte_offset:.6f}")
    print(f"fit loss: {loss:.10e}")


if __name__ == "__main__":
    main()
