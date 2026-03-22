#!/usr/bin/env python3
"""Estimate true tr0/dtr from fixed-trg coincidence calibration.

Assumptions (same linear model used in this project):
- True turn length: tr(k) = tr0 + dtr*k
- Radius grows linearly with turn index: r(k) = r_min + k*dr
- Therefore tr(r) scales linearly with radius, so tr_max/tr0 = r_max/r_min

Inputs:
- r_min, r_max, r_coincidence
- trg: fixed guessed turn length used for the calibration burn (dtr=0 in generated pattern)
- d_max: total bytes written for the track
Optional:
- d_coincident_measured (or infer from area fraction)

Outputs:
- estimated tr0, dtr
- estimated k_max, k_coincident
- predicted d_coincident and residual checks
"""

from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path

DECIMAL_MB = 1_000_000


def _solve_kmax_from_dmax(tr0: float, a: float, d_max: float) -> float:
    # d_max/tr0 = k + (a-1)(k-1)/2
    return (2.0 * (d_max / tr0) + (a - 1.0)) / (a + 1.0)


def _best_rational_for_lobes(
    y_target: float,
    lobes: int,
    spokes: int,
    max_den: int,
    lobe_tol: float,
) -> tuple[int, int, float]:
    """Find p/q close to y_target that predicts the observed lobe count."""
    best_p = 0
    best_q = 1
    best_y = y_target
    best_cost = float("inf")
    for q in range(1, max_den + 1):
        # Keep numerator search local around target.
        p_center = int(round(y_target * q))
        for p in range(max(1, p_center - 3), p_center + 4):
            if math.gcd(p, q) != 1:
                continue
            y = p / q
            lobe_err = abs((spokes * y) - lobes)
            if lobe_err > lobe_tol:
                continue
            # Prefer values that match y_target, then simpler rationals.
            cost = abs(y - y_target) + (0.0005 * q)
            if cost < best_cost:
                best_cost = cost
                best_p = p
                best_q = q
                best_y = y
    if best_p == 0:
        # Fall back to nearest reduced m/spokes if no rational passed lobe gate.
        g = math.gcd(lobes, spokes)
        return lobes // g, spokes // g, lobes / float(spokes)
    return best_p, best_q, best_y


def _fit_tr0_from_ratio_points(r_min: float, trg: float, points: list[tuple[float, float]]) -> float:
    """Least-squares fit for tr0 using model y = (tr0/trg)*(r/r_min)."""
    num = 0.0
    den = 0.0
    for r_i, y_i in points:
        z = r_i / r_min
        num += z * y_i
        den += z * z
    if den <= 0:
        raise ValueError("degenerate fit")
    t = num / den  # t = tr0/trg
    return t * trg


def _try_parse_float(values: list[str]) -> float | None:
    for v in values:
        try:
            return float(v)
        except ValueError:
            continue
    return None


def _read_rings_csv(path: Path) -> tuple[list[tuple[float, int]], float | None, float | None]:
    rows: list[tuple[float, int]] = []
    r_min_meta: float | None = None
    r_max_meta: float | None = None
    with path.open("r", newline="") as f:
        reader = csv.reader(f)
        for row in reader:
            if not row:
                continue
            if row[0].strip().startswith("#"):
                continue
            if len(row) < 2:
                continue
            key = row[0].strip().lower()
            rest = [c.strip() for c in row[1:]]
            if key in ("min", "rmin", "r_min"):
                v = _try_parse_float(rest)
                if v is not None:
                    r_min_meta = v
                continue
            if key in ("max", "rmax", "r_max"):
                v = _try_parse_float(rest)
                if v is not None:
                    r_max_meta = v
                continue
            a = row[0].strip()
            b = row[1].strip()
            try:
                r = float(a)
                lobes = int(float(b))
            except ValueError:
                # Header row or junk row; skip.
                continue
            rows.append((r, lobes))
    if not rows:
        raise ValueError(f"no usable rows in {path}")
    return rows, r_min_meta, r_max_meta


def _read_data_radius_csv(path: Path, unit: str) -> tuple[list[tuple[float, float]], float | None, float | None]:
    rows: list[tuple[float, float]] = []
    r_min_meta: float | None = None
    r_max_meta: float | None = None
    with path.open("r", newline="") as f:
        reader = csv.reader(f)
        for row in reader:
            if not row:
                continue
            if row[0].strip().startswith("#"):
                continue
            if len(row) < 2:
                continue
            key = row[0].strip().lower()
            rest = [c.strip() for c in row[1:]]
            if key in ("min", "rmin", "r_min"):
                v = _try_parse_float(rest)
                if v is not None:
                    r_min_meta = v
                continue
            if key in ("max", "rmax", "r_max"):
                v = _try_parse_float(rest)
                if v is not None:
                    r_max_meta = v
                continue
            a = row[0].strip()
            b = row[1].strip()
            try:
                x = float(a)
                r = float(b)
            except ValueError:
                continue
            if unit == "mb":
                x *= DECIMAL_MB
            rows.append((x, r))
    if not rows:
        raise ValueError(f"no usable rows in {path}")
    return rows, r_min_meta, r_max_meta


def _bytes_to_turns_continuous(bytes_v: float, tr0: float, dtr: float) -> float:
    # bytes = tr0*k + 0.5*dtr*k*(k-1)
    # => 0.5*dtr*k^2 + (tr0 - 0.5*dtr)k - bytes = 0
    if bytes_v < 0:
        raise ValueError("bytes must be >= 0")
    if dtr == 0:
        return bytes_v / tr0
    a = 0.5 * dtr
    b = tr0 - 0.5 * dtr
    c = -bytes_v
    disc = b * b - 4.0 * a * c
    if disc < 0:
        disc = 0.0
    return (-b + math.sqrt(disc)) / (2.0 * a)


def _predict_radius_from_bytes(
    bytes_v: float,
    tr0: float,
    dtr: float,
    r_min: float,
    r_max: float,
    d_max: float,
) -> float:
    k = _bytes_to_turns_continuous(bytes_v, tr0=tr0, dtr=dtr)
    k_max = _bytes_to_turns_continuous(d_max, tr0=tr0, dtr=dtr)
    if k_max <= 0:
        raise ValueError("invalid k_max")
    f = k / k_max
    return r_min + (r_max - r_min) * f


def _fit_affine_radius(u_vals: list[float], r_vals: list[float], w_vals: list[float]) -> tuple[float, float]:
    # Weighted least squares for r ~= a + b*u.
    sw = sum(w_vals)
    su = sum(w * u for w, u in zip(w_vals, u_vals))
    sr = sum(w * r for w, r in zip(w_vals, r_vals))
    suu = sum(w * u * u for w, u in zip(w_vals, u_vals))
    sur = sum(w * u * r for w, u, r in zip(w_vals, u_vals, r_vals))
    det = sw * suu - su * su
    if det <= 1e-12:
        raise ValueError("degenerate affine radius fit")
    a = (sr * suu - su * sur) / det
    b = (sw * sur - su * sr) / det
    return a, b


def solve_dtr_from_data_points(
    r_min: float | None,
    r_max: float | None,
    d_max: float,
    tr0_fixed: float,
    points: list[tuple[float, float]],
    dtr_min: float,
    dtr_max: float,
    radius_fit_mode: str,
    anchor_weight: float,
    byte_offset_fit: bool,
    byte_offset_bytes: float,
    byte_offset_min: float,
    byte_offset_max: float,
) -> dict:
    if d_max <= 0:
        raise ValueError("d_max must be > 0")
    if tr0_fixed <= 0:
        raise ValueError("tr0_fixed must be > 0")
    if not (0 < dtr_min < dtr_max):
        raise ValueError("must satisfy 0 < dtr_min < dtr_max")
    if len(points) < 2:
        raise ValueError("need at least two data points")
    if radius_fit_mode not in ("fixed", "soft", "free"):
        raise ValueError("radius_fit_mode must be one of: fixed, soft, free")
    if anchor_weight < 0:
        raise ValueError("anchor_weight must be >= 0")
    if byte_offset_min > byte_offset_max:
        raise ValueError("byte_offset_min must be <= byte_offset_max")

    if radius_fit_mode == "fixed":
        if r_min is None or r_max is None:
            raise ValueError("fixed radius mode needs r_min and r_max")
        if r_min <= 0:
            raise ValueError("r_min must be > 0")
        if r_max <= r_min:
            raise ValueError("must satisfy r_max > r_min")

    if r_min is not None and r_max is not None and r_max > r_min:
        clean = [(d, r) for (d, r) in points if 0.0 <= d <= d_max and r_min < r < r_max]
    else:
        clean = [(d, r) for (d, r) in points if 0.0 <= d <= d_max]
    if len(clean) < 2:
        raise ValueError("need at least two valid points within ranges")

    def loss(dtr: float, byte_offset: float) -> float:
        k_max = _bytes_to_turns_continuous(d_max, tr0=tr0_fixed, dtr=dtr)
        if k_max <= 0:
            return float("inf")

        # Build normalized turn positions u in [0,1]-ish.
        u = []
        for d_i, _ in clean:
            db = d_i + byte_offset
            if db < 0.0 or db > d_max:
                return float("inf")
            u.append(_bytes_to_turns_continuous(db, tr0=tr0_fixed, dtr=dtr) / k_max)
        r_obs = [r for _, r in clean]

        if radius_fit_mode == "fixed":
            assert r_min is not None and r_max is not None
            a = r_min
            b = r_max - r_min
        else:
            uu = list(u)
            rr = list(r_obs)
            ww = [1.0] * len(uu)
            if radius_fit_mode == "soft" and r_min is not None and r_max is not None and anchor_weight > 0:
                uu.extend([0.0, 1.0])
                rr.extend([r_min, r_max])
                ww.extend([anchor_weight, anchor_weight])
            a, b = _fit_affine_radius(uu, rr, ww)

        s = 0.0
        for u_i, r_i in zip(u, r_obs):
            e = (a + b * u_i) - r_i
            s += e * e
        return s

    def optimize_dtr_for_offset(byte_offset: float) -> tuple[float, float]:
        n = 220
        best_d = dtr_min
        best_l = float("inf")
        step = (dtr_max - dtr_min) / n
        for i in range(n + 1):
            dd = dtr_min + i * step
            l = loss(dd, byte_offset)
            if l < best_l:
                best_l = l
                best_d = dd

        lo = max(dtr_min, best_d - step * 3.0)
        hi = min(dtr_max, best_d + step * 3.0)
        gr = (math.sqrt(5.0) - 1.0) / 2.0
        c = hi - gr * (hi - lo)
        d = lo + gr * (hi - lo)
        fc = loss(c, byte_offset)
        fd = loss(d, byte_offset)
        for _ in range(80):
            if fc < fd:
                hi = d
                d = c
                fd = fc
                c = hi - gr * (hi - lo)
                fc = loss(c, byte_offset)
            else:
                lo = c
                c = d
                fc = fd
                d = lo + gr * (hi - lo)
                fd = loss(d, byte_offset)
        d_best = 0.5 * (lo + hi)
        return d_best, loss(d_best, byte_offset)

    if byte_offset_fit:
        lo_b = byte_offset_min
        hi_b = byte_offset_max
        best_b = 0.0
        best_d = dtr_min
        best_l = float("inf")
        for _ in range(5):
            steps = 60
            if hi_b <= lo_b:
                break
            step_b = (hi_b - lo_b) / steps
            for i in range(steps + 1):
                b = lo_b + i * step_b
                d, l = optimize_dtr_for_offset(b)
                if l < best_l:
                    best_l = l
                    best_b = b
                    best_d = d
            lo_b = max(byte_offset_min, best_b - 3.0 * step_b)
            hi_b = min(byte_offset_max, best_b + 3.0 * step_b)
        dtr_fit = best_d
        fit_loss = best_l
        byte_offset_fit_val = best_b
    else:
        dtr_fit, fit_loss = optimize_dtr_for_offset(byte_offset_bytes)
        byte_offset_fit_val = byte_offset_bytes

    k_max = _bytes_to_turns_continuous(d_max, tr0=tr0_fixed, dtr=dtr_fit)
    tr_max = tr0_fixed + dtr_fit * k_max

    # Final affine mapping for reporting.
    u_clean = [
        _bytes_to_turns_continuous(d_i + byte_offset_fit_val, tr0=tr0_fixed, dtr=dtr_fit) / k_max for d_i, _ in clean
    ]
    r_clean = [r for _, r in clean]
    if radius_fit_mode == "fixed":
        assert r_min is not None and r_max is not None
        a_fit = r_min
        b_fit = r_max - r_min
    else:
        uu = list(u_clean)
        rr = list(r_clean)
        ww = [1.0] * len(uu)
        if radius_fit_mode == "soft" and r_min is not None and r_max is not None and anchor_weight > 0:
            uu.extend([0.0, 1.0])
            rr.extend([r_min, r_max])
            ww.extend([anchor_weight, anchor_weight])
        a_fit, b_fit = _fit_affine_radius(uu, rr, ww)

    details = []
    for (d_i, r_obs), u_i in zip(clean, u_clean):
        r_pred = a_fit + b_fit * u_i
        details.append(
            {
                "bytes": d_i,
                "radius_obs": r_obs,
                "radius_pred": r_pred,
                "residual": r_pred - r_obs,
            }
        )
    return {
        "mode": "dtr-from-data",
        "tr0": tr0_fixed,
        "dtr": dtr_fit,
        "tr_max": tr_max,
        "k_max": k_max,
        "fit_loss": fit_loss,
        "radius_fit_mode": radius_fit_mode,
        "radius_min_fit": a_fit,
        "radius_max_fit": a_fit + b_fit,
        "byte_offset_fit": byte_offset_fit_val,
        "data_points": details,
    }


def solve_tr0_dtr(
    r_min: float,
    r_max: float,
    r_coincidence: float,
    trg: float,
    d_max: float,
) -> dict:
    if r_min <= 0:
        raise ValueError("r_min must be > 0")
    if not (r_min < r_coincidence < r_max):
        raise ValueError("must satisfy r_min < r_coincidence < r_max")
    if trg <= 0 or d_max <= 0:
        raise ValueError("trg and d_max must be > 0")

    a = r_max / r_min
    f = (r_coincidence - r_min) / (r_max - r_min)

    # From trg/tr0 == r_coincidence/r_min.
    tr0 = trg / (r_coincidence / r_min)
    tr_max = tr0 * a

    # d_max = sum_{i=0}^{k_max-1}(tr0 + dtr*i)
    # and dtr*k_max = tr_max - tr0 = tr0*(a-1).
    # Closed form for k_max (continuous turn count):
    # d_max/tr0 = k_max + (a-1)(k_max-1)/2
    k_max = (2.0 * (d_max / tr0) + (a - 1.0)) / (a + 1.0)
    if k_max <= 0:
        raise ValueError("derived non-positive k_max")

    dtr = tr0 * (a - 1.0) / k_max

    # Coincidence turn from radius fraction.
    k_c = k_max * f

    # Consistency check: tr(k_c) should equal trg.
    trg_pred = tr0 + dtr * k_c

    def bytes_to_turns(k: float) -> float:
        return tr0 * k + 0.5 * dtr * k * (k - 1.0)

    d_coincident_pred = bytes_to_turns(k_c)

    # Area-based share for constant areal data density.
    area_frac = ((r_coincidence * r_coincidence) - (r_min * r_min)) / ((r_max * r_max) - (r_min * r_min))
    d_coincident_area = d_max * area_frac

    return {
        "tr0": tr0,
        "dtr": dtr,
        "tr_max": tr_max,
        "k_max": k_max,
        "k_coincident": k_c,
        "trg_pred": trg_pred,
        "d_coincident_pred": d_coincident_pred,
        "d_coincident_area": d_coincident_area,
        "area_frac": area_frac,
    }


def solve_from_ring_lobes(
    r_min: float,
    r_max: float,
    trg: float,
    d_max: float,
    rings: list[tuple[float, int]],
    spokes: int,
    max_den: int,
    lobe_tol: float,
    fixed_tr0: float | None = None,
    dtr_min: float = 0.5,
    dtr_max: float = 3.0,
) -> dict:
    if r_min <= 0:
        raise ValueError("r_min must be > 0")
    if r_max <= r_min:
        raise ValueError("must satisfy r_max > r_min")
    if trg <= 0 or d_max <= 0:
        raise ValueError("trg and d_max must be > 0")
    if spokes < 2:
        raise ValueError("spokes must be >= 2")
    if max_den < 1:
        raise ValueError("max_den must be >= 1")
    if not (0 < dtr_min < dtr_max):
        raise ValueError("must satisfy 0 < dtr_min < dtr_max")

    clean: list[tuple[float, int]] = []
    for r_i, m_i in rings:
        if not (r_min < r_i < r_max):
            continue
        if m_i < 1:
            continue
        clean.append((r_i, m_i))
    if not clean:
        raise ValueError("no valid rings within (r_min, r_max)")

    # If the caller gives one exact coincidence ring, use the exact closed form.
    if fixed_tr0 is None and len(clean) == 1 and clean[0][1] == spokes:
        out = solve_tr0_dtr(
            r_min=r_min,
            r_max=r_max,
            r_coincidence=clean[0][0],
            trg=trg,
            d_max=d_max,
        )
        out["mode"] = "single-ring-coincidence"
        out["ring_assignments"] = [
            {
                "radius": clean[0][0],
                "lobes": clean[0][1],
                "p": 1,
                "q": 1,
                "ratio": 1.0,
            }
        ]
        return out

    # Pass 1: naive ratios from lobe count only.
    points1 = [(r_i, m_i / float(spokes)) for (r_i, m_i) in clean]
    tr0_1 = _fit_tr0_from_ratio_points(r_min=r_min, trg=trg, points=points1)

    # Pass 2: infer per-ring p/q near pass-1 prediction, constrained by observed lobes.
    assigned: list[dict] = []
    points2: list[tuple[float, float]] = []
    for r_i, m_i in clean:
        y_pred = (tr0_1 / trg) * (r_i / r_min)
        p, q, y_use = _best_rational_for_lobes(
            y_target=y_pred,
            lobes=m_i,
            spokes=spokes,
            max_den=max_den,
            lobe_tol=lobe_tol,
        )
        points2.append((r_i, y_use))
        assigned.append(
            {
                "radius": r_i,
                "lobes": m_i,
                "p": p,
                "q": q,
                "ratio": y_use,
                "ratio_naive": m_i / float(spokes),
            }
        )

    tr0 = fixed_tr0 if fixed_tr0 is not None else _fit_tr0_from_ratio_points(r_min=r_min, trg=trg, points=points2)
    a = r_max / r_min

    if fixed_tr0 is not None:
        # With fixed tr0, fit dtr directly to ring-ratio observations.
        span = max(r_max - r_min, 1e-12)

        def loss_for_dtr(dtr_v: float) -> float:
            if dtr_v <= 0:
                return float("inf")
            k_max_v = _bytes_to_turns_continuous(d_max, tr0=tr0, dtr=dtr_v)
            if k_max_v <= 0:
                return float("inf")
            s = 0.0
            for item in assigned:
                f = (item["radius"] - r_min) / span
                k_i = k_max_v * f
                y_fit_v = (tr0 + dtr_v * k_i) / trg
                e = y_fit_v - item["ratio"]
                s += e * e
            return s

        # Coarse grid + golden-section refinement.
        n = 300
        step = (dtr_max - dtr_min) / n
        best_d = dtr_min
        best_l = float("inf")
        for i in range(n + 1):
            d = dtr_min + i * step
            l = loss_for_dtr(d)
            if l < best_l:
                best_l = l
                best_d = d
        lo = max(dtr_min, best_d - 4.0 * step)
        hi = min(dtr_max, best_d + 4.0 * step)
        gr = (math.sqrt(5.0) - 1.0) / 2.0
        c = hi - gr * (hi - lo)
        d = lo + gr * (hi - lo)
        fc = loss_for_dtr(c)
        fd = loss_for_dtr(d)
        for _ in range(90):
            if fc < fd:
                hi = d
                d = c
                fd = fc
                c = hi - gr * (hi - lo)
                fc = loss_for_dtr(c)
            else:
                lo = c
                c = d
                fc = fd
                d = lo + gr * (hi - lo)
                fd = loss_for_dtr(d)
        dtr = 0.5 * (lo + hi)
        k_max = _bytes_to_turns_continuous(d_max, tr0=tr0, dtr=dtr)
        tr_max = tr0 + dtr * k_max
    else:
        tr_max = tr0 * a
        k_max = _solve_kmax_from_dmax(tr0=tr0, a=a, d_max=d_max)
        if k_max <= 0:
            raise ValueError("derived non-positive k_max")
        dtr = tr0 * (a - 1.0) / k_max

    # Residual in ratio-space.
    loss = 0.0
    for item in assigned:
        if fixed_tr0 is not None:
            f = (item["radius"] - r_min) / max(r_max - r_min, 1e-12)
            k_i = k_max * f
            y_fit = (tr0 + dtr * k_i) / trg
        else:
            y_fit = (tr0 / trg) * (item["radius"] / r_min)
        e = y_fit - item["ratio"]
        loss += e * e
        item["ratio_fit"] = y_fit
        item["residual"] = e

    return {
        "mode": "multi-ring-lobes-fixed-tr0" if fixed_tr0 is not None else "multi-ring-lobes",
        "tr0": tr0,
        "dtr": dtr,
        "tr_max": tr_max,
        "k_max": k_max,
        "fit_loss": loss,
        "ring_assignments": assigned,
    }


def solve_hybrid_tr0_dtr(
    rings: list[tuple[float, int]],
    rings_rmin: float,
    rings_rmax: float,
    data_points: list[tuple[float, float]],
    data_rmin: float,
    data_rmax: float,
    d_max: float,
    trg: float,
    spokes: int,
    max_den: int,
    lobe_tol: float,
    tr0_min: float,
    tr0_max: float,
    dtr_min: float,
    dtr_max: float,
    weight_tr: float,
    weight_data: float,
    data_anchor_weight: float,
    loss_combine: str,
    data_byte_offset_fit: bool,
    data_byte_offset_bytes: float,
    data_byte_offset_min: float,
    data_byte_offset_max: float,
) -> dict:
    if rings_rmin <= 0 or rings_rmax <= rings_rmin:
        raise ValueError("invalid rings r_min/r_max")
    if data_rmin <= 0 or data_rmax <= data_rmin:
        raise ValueError("invalid data r_min/r_max")
    if not (tr0_min > 0 and tr0_max > tr0_min):
        raise ValueError("invalid tr0 bounds")
    if not (dtr_min > 0 and dtr_max > dtr_min):
        raise ValueError("invalid dtr bounds")
    if d_max <= 0:
        raise ValueError("d_max must be > 0")
    if weight_tr < 0 or weight_data < 0:
        raise ValueError("weights must be >= 0")
    if weight_tr == 0 and weight_data == 0:
        raise ValueError("at least one weight must be > 0")
    if data_anchor_weight < 0:
        raise ValueError("data_anchor_weight must be >= 0")
    if loss_combine not in ("sum", "geomean"):
        raise ValueError("loss_combine must be one of: sum, geomean")
    if data_byte_offset_min > data_byte_offset_max:
        raise ValueError("data_byte_offset_min must be <= data_byte_offset_max")
    if not rings:
        raise ValueError("rings CSV has no points")
    if len(data_points) < 2:
        raise ValueError("data CSV needs at least two points")

    # Per request: normalize each disk's radii by mean(r_min, r_max).
    rings_scale = 0.5 * (rings_rmin + rings_rmax)
    data_scale = 0.5 * (data_rmin + data_rmax)
    rrmin = rings_rmin / rings_scale
    r_norm = [(r / rings_scale, m) for (r, m) in rings if rings_rmin < r < rings_rmax and m >= 1]
    d_norm = [(b, r / data_scale) for (b, r) in data_points if data_rmin < r < data_rmax]
    if not r_norm:
        raise ValueError("no valid ring points after filtering")
    if len(d_norm) < 2:
        raise ValueError("not enough valid data points after filtering")

    def _loss(tr0_v: float, dtr_v: float, byte_offset: float) -> tuple[float, float, float]:
        # Constant-tr term: ratio-space residual (uses inferred p/q per ring).
        l_tr = 0.0
        for r_i, m_i in r_norm:
            y_pred = (tr0_v / trg) * (r_i / rrmin)
            _p, _q, y_use = _best_rational_for_lobes(
                y_target=y_pred,
                lobes=m_i,
                spokes=spokes,
                max_den=max_den,
                lobe_tol=lobe_tol,
            )
            e = y_pred - y_use
            l_tr += e * e
        l_tr /= float(len(r_norm))

        # Constant-data term: fit affine mapping r_norm ~= a + b*u(bytes; tr0,dtr),
        # where u is referenced to full-track d_max.
        k_max = _bytes_to_turns_continuous(d_max, tr0=tr0_v, dtr=dtr_v)
        if k_max <= 0:
            return float("inf"), float("inf"), float("inf")
        u = []
        r_obs = []
        for b_i, r_i in d_norm:
            bb = b_i + byte_offset
            if bb < 0.0 or bb > d_max:
                return float("inf"), float("inf"), float("inf")
            k_i = _bytes_to_turns_continuous(bb, tr0=tr0_v, dtr=dtr_v)
            u.append(k_i / k_max)
            r_obs.append(r_i)
        try:
            uu = list(u)
            rr = list(r_obs)
            ww = [1.0] * len(uu)
            if data_anchor_weight > 0:
                uu.extend([0.0, 1.0])
                rr.extend([data_rmin / data_scale, data_rmax / data_scale])
                ww.extend([data_anchor_weight, data_anchor_weight])
            a, b = _fit_affine_radius(uu, rr, ww)
        except ValueError:
            return float("inf"), float("inf"), float("inf")
        l_data = 0.0
        for uu, rr in zip(u, r_obs):
            e = (a + b * uu) - rr
            l_data += e * e
        l_data /= float(len(u))
        ltr_w = max(weight_tr * l_tr, 1e-20)
        ldata_w = max(weight_data * l_data, 1e-20)
        if loss_combine == "geomean":
            total = math.sqrt(ltr_w * ldata_w)
        else:
            total = ltr_w + ldata_w
        return total, l_tr, l_data

    # Progressive search: optional byte-offset + 2D (tr0,dtr) refinement.
    t_lo, t_hi = tr0_min, tr0_max
    d_lo, d_hi = dtr_min, dtr_max
    b_lo, b_hi = data_byte_offset_min, data_byte_offset_max
    best_l = float("inf")
    best_t = tr0_min
    best_d = dtr_min
    best_b = data_byte_offset_bytes
    best_ltr = float("inf")
    best_ldata = float("inf")
    for _ in range(6):
        nt = 45
        nd = 45
        nb = 1
        if data_byte_offset_fit:
            nb = 21
        dt = (t_hi - t_lo) / max(1, nt - 1)
        dd = (d_hi - d_lo) / max(1, nd - 1)
        db = (b_hi - b_lo) / max(1, nb - 1)
        for bi in range(nb):
            bo = data_byte_offset_bytes if not data_byte_offset_fit else (b_lo + bi * db)
            for i in range(nt):
                t = t_lo + i * dt
                for j in range(nd):
                    d = d_lo + j * dd
                    l, ltr, ldata = _loss(t, d, bo)
                    if l < best_l:
                        best_l = l
                        best_t = t
                        best_d = d
                        best_b = bo
                        best_ltr = ltr
                        best_ldata = ldata
        t_span = max(dt * 4.0, 1e-6)
        d_span = max(dd * 4.0, 1e-9)
        t_lo = max(tr0_min, best_t - t_span)
        t_hi = min(tr0_max, best_t + t_span)
        d_lo = max(dtr_min, best_d - d_span)
        d_hi = min(dtr_max, best_d + d_span)
        if data_byte_offset_fit:
            b_span = max(db * 4.0, 1.0)
            b_lo = max(data_byte_offset_min, best_b - b_span)
            b_hi = min(data_byte_offset_max, best_b + b_span)

    return {
        "mode": "hybrid-tr0-dtr",
        "tr0": best_t,
        "dtr": best_d,
        "byte_offset_fit": best_b,
        "fit_loss": best_l,
        "fit_loss_tr": best_ltr,
        "fit_loss_data": best_ldata,
        "loss_combine": loss_combine,
        "rings_points_used": len(r_norm),
        "data_points_used": len(d_norm),
        "rings_scale_mean": rings_scale,
        "data_scale_mean": data_scale,
    }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Estimate tr0/dtr from fixed-trg coincidence radius")
    p.add_argument(
        "--mode",
        choices=("tr0-from-trg", "dtr-from-data", "hybrid-fit"),
        default="tr0-from-trg",
        help="Choose tr0 calibration from constant-tr rings or dtr fit from constant-data points",
    )
    p.add_argument(
        "--r-min",
        type=float,
        help="Inner writable radius (optional if CSV includes metadata row like min,<value>)",
    )
    p.add_argument(
        "--r-max",
        type=float,
        help="Outer writable radius (optional if CSV includes metadata row like max,<value>)",
    )
    p.add_argument("--r-coincidence", type=float, help="Radius where line is best formed")
    p.add_argument(
        "--rings-csv",
        type=Path,
        help="CSV rows: radius,lobes; optional metadata rows: min,<value> and max,<value>",
    )
    p.add_argument("--spokes", type=int, default=12, help="Spoke count used in the pattern")
    p.add_argument("--max-den", type=int, default=24, help="Max denominator for inferred p/q per ring")
    p.add_argument(
        "--lobe-tol",
        type=float,
        default=0.35,
        help="Tolerance for spoke*lratio vs observed lobes during p/q assignment",
    )
    p.add_argument("--trg", type=float, help="Fixed guessed turn length used in calibration")
    p.add_argument("--d-max", type=float, help="Total bytes written in the track")
    p.add_argument(
        "--data-csv",
        type=Path,
        help="CSV rows: data_offset,radius for constant-data mode; optional metadata rows: min,<value>, max,<value>",
    )
    p.add_argument(
        "--data-unit",
        choices=("bytes", "mb"),
        default="mb",
        help="Unit for first data-csv column",
    )
    p.add_argument("--fixed-tr0", type=float, help="Fixed tr0 value for dtr-from-data mode")
    p.add_argument(
        "--dtr-min",
        type=float,
        default=0.8,
        help="Minimum dtr search bound (used by dtr-from-data and tr0-from-trg with --fixed-tr0)",
    )
    p.add_argument(
        "--dtr-max",
        type=float,
        default=2.2,
        help="Maximum dtr search bound (used by dtr-from-data and tr0-from-trg with --fixed-tr0)",
    )
    p.add_argument(
        "--radius-fit-mode",
        choices=("fixed", "soft", "free"),
        default="free",
        help="In dtr-from-data: fixed uses r-min/r-max, soft down-weights them, free ignores them",
    )
    p.add_argument(
        "--anchor-weight",
        type=float,
        default=0.05,
        help="Weight of r-min/r-max anchors when --radius-fit-mode soft",
    )
    p.add_argument(
        "--fit-byte-offset",
        action="store_true",
        help="In dtr-from-data, jointly fit a global byte offset for data positions",
    )
    p.add_argument(
        "--byte-offset-bytes",
        type=float,
        default=0.0,
        help="Fixed byte offset added to each data point when --fit-byte-offset is not used",
    )
    p.add_argument(
        "--byte-offset-min",
        type=float,
        default=-20_000_000.0,
        help="Minimum byte offset in joint-fit mode",
    )
    p.add_argument(
        "--byte-offset-max",
        type=float,
        default=20_000_000.0,
        help="Maximum byte offset in joint-fit mode",
    )
    p.add_argument("--hybrid-rings-csv", type=Path, help="Constant-tr rings CSV for hybrid-fit mode")
    p.add_argument("--hybrid-data-csv", type=Path, help="Constant-data CSV for hybrid-fit mode")
    p.add_argument(
        "--hybrid-data-unit",
        choices=("bytes", "mb"),
        default="mb",
        help="Unit for first column in --hybrid-data-csv",
    )
    p.add_argument("--tr0-min", type=float, default=21000.0, help="Hybrid fit lower bound for tr0")
    p.add_argument("--tr0-max", type=float, default=25000.0, help="Hybrid fit upper bound for tr0")
    p.add_argument("--hybrid-dtr-min", type=float, default=1.0, help="Hybrid fit lower bound for dtr")
    p.add_argument("--hybrid-dtr-max", type=float, default=1.8, help="Hybrid fit upper bound for dtr")
    p.add_argument("--hybrid-weight-tr", type=float, default=1.0, help="Weight of constant-tr term in hybrid fit")
    p.add_argument(
        "--hybrid-weight-data",
        type=float,
        default=1.0,
        help="Weight of constant-data term in hybrid fit",
    )
    p.add_argument(
        "--hybrid-data-anchor-weight",
        type=float,
        default=0.1,
        help="Soft weight for data CSV min/max anchors in hybrid fit",
    )
    p.add_argument(
        "--hybrid-loss-combine",
        choices=("sum", "geomean"),
        default="geomean",
        help="How to combine constant-tr and constant-data losses in hybrid fit",
    )
    p.add_argument(
        "--hybrid-fit-byte-offset",
        action="store_true",
        help="Hybrid: jointly fit a global byte offset for data CSV points",
    )
    p.add_argument(
        "--hybrid-byte-offset-bytes",
        type=float,
        default=0.0,
        help="Hybrid: fixed byte offset if --hybrid-fit-byte-offset is not used",
    )
    p.add_argument(
        "--hybrid-byte-offset-min",
        type=float,
        default=-20_000_000.0,
        help="Hybrid: minimum byte offset when fitting",
    )
    p.add_argument(
        "--hybrid-byte-offset-max",
        type=float,
        default=20_000_000.0,
        help="Hybrid: maximum byte offset when fitting",
    )
    p.add_argument(
        "--d-coincident-measured",
        type=float,
        help="Optional measured bytes at coincidence (if known separately)",
    )
    p.add_argument("--json", action="store_true", help="Machine-readable output")
    return p


def main() -> None:
    args = build_parser().parse_args()
    if args.mode == "hybrid-fit":
        if args.d_max is None:
            raise SystemExit("--d-max is required in --mode hybrid-fit")
        if args.trg is None:
            raise SystemExit("--trg is required in --mode hybrid-fit")
        if args.hybrid_rings_csv is None or args.hybrid_data_csv is None:
            raise SystemExit("--hybrid-rings-csv and --hybrid-data-csv are required in --mode hybrid-fit")
        rings, rings_rmin_meta, rings_rmax_meta = _read_rings_csv(args.hybrid_rings_csv)
        data_points, data_rmin_meta, data_rmax_meta = _read_data_radius_csv(args.hybrid_data_csv, unit=args.hybrid_data_unit)
        rings_rmin = args.r_min if args.r_min is not None else rings_rmin_meta
        rings_rmax = args.r_max if args.r_max is not None else rings_rmax_meta
        if rings_rmin is None or rings_rmax is None:
            raise SystemExit("Hybrid needs ring-disk min/max: pass --r-min/--r-max or add min,max rows to rings CSV")
        if data_rmin_meta is None or data_rmax_meta is None:
            raise SystemExit("Hybrid needs data-disk min/max rows in --hybrid-data-csv")
        out = solve_hybrid_tr0_dtr(
            rings=rings,
            rings_rmin=rings_rmin,
            rings_rmax=rings_rmax,
            data_points=data_points,
            data_rmin=data_rmin_meta,
            data_rmax=data_rmax_meta,
            d_max=args.d_max,
            trg=args.trg,
            spokes=args.spokes,
            max_den=args.max_den,
            lobe_tol=args.lobe_tol,
            tr0_min=args.tr0_min,
            tr0_max=args.tr0_max,
            dtr_min=args.hybrid_dtr_min,
            dtr_max=args.hybrid_dtr_max,
            weight_tr=args.hybrid_weight_tr,
            weight_data=args.hybrid_weight_data,
            data_anchor_weight=args.hybrid_data_anchor_weight,
            loss_combine=args.hybrid_loss_combine,
            data_byte_offset_fit=args.hybrid_fit_byte_offset,
            data_byte_offset_bytes=args.hybrid_byte_offset_bytes,
            data_byte_offset_min=args.hybrid_byte_offset_min,
            data_byte_offset_max=args.hybrid_byte_offset_max,
        )
    elif args.mode == "dtr-from-data":
        if args.d_max is None:
            raise SystemExit("--d-max is required in --mode dtr-from-data")
        if args.fixed_tr0 is None:
            raise SystemExit("--fixed-tr0 is required in --mode dtr-from-data")
        if args.data_csv is None:
            raise SystemExit("--data-csv is required in --mode dtr-from-data")
        points, r_min_meta, r_max_meta = _read_data_radius_csv(args.data_csv, unit=args.data_unit)
        r_min = args.r_min if args.r_min is not None else r_min_meta
        r_max = args.r_max if args.r_max is not None else r_max_meta
        if args.radius_fit_mode == "fixed" and (r_min is None or r_max is None):
            raise SystemExit(
                "fixed radius-fit-mode needs r-range: pass --r-min/--r-max or include CSV rows min,<px>,max,<px>"
            )
        out = solve_dtr_from_data_points(
            r_min=r_min,
            r_max=r_max,
            d_max=args.d_max,
            tr0_fixed=args.fixed_tr0,
            points=points,
            dtr_min=args.dtr_min,
            dtr_max=args.dtr_max,
            radius_fit_mode=args.radius_fit_mode,
            anchor_weight=args.anchor_weight,
            byte_offset_fit=args.fit_byte_offset,
            byte_offset_bytes=args.byte_offset_bytes,
            byte_offset_min=args.byte_offset_min,
            byte_offset_max=args.byte_offset_max,
        )
    else:
        if args.d_max is None:
            raise SystemExit("--d-max is required in --mode tr0-from-trg")
        if args.trg is None:
            raise SystemExit("--trg is required in --mode tr0-from-trg")
        if args.rings_csv is None and args.r_coincidence is None:
            raise SystemExit("Provide either --r-coincidence or --rings-csv")
        if args.rings_csv is not None and args.r_coincidence is not None:
            raise SystemExit("Use either --r-coincidence or --rings-csv, not both")
        if args.rings_csv is not None:
            rings, r_min_meta, r_max_meta = _read_rings_csv(args.rings_csv)
            r_min = args.r_min if args.r_min is not None else r_min_meta
            r_max = args.r_max if args.r_max is not None else r_max_meta
            if r_min is None or r_max is None:
                raise SystemExit(
                    "Need r-range: pass --r-min/--r-max or include CSV metadata rows like 'min,<px>' and 'max,<px>'"
                )
            out = solve_from_ring_lobes(
                r_min=r_min,
                r_max=r_max,
                trg=args.trg,
                d_max=args.d_max,
                rings=rings,
                spokes=args.spokes,
                max_den=args.max_den,
                lobe_tol=args.lobe_tol,
                fixed_tr0=args.fixed_tr0,
            )
        else:
            if args.r_min is None or args.r_max is None:
                raise SystemExit("--r-min and --r-max are required with --r-coincidence")
            out = solve_tr0_dtr(
                r_min=args.r_min,
                r_max=args.r_max,
                r_coincidence=args.r_coincidence,
                trg=args.trg,
                d_max=args.d_max,
            )
            out["mode"] = "single-radius"

    d_meas = args.d_coincident_measured
    if args.json:
        items = [
            f'"mode":"{out.get("mode","unknown")}"',
            f'"tr0":{out["tr0"]:.10f}',
            f'"dtr":{out["dtr"]:.10f}',
        ]
        if "k_max" in out:
            items.append(f'"k_max":{out["k_max"]:.10f}')
        if "k_coincident" in out:
            items.append(f'"k_coincidence":{out["k_coincident"]:.10f}')
        if "trg_pred" in out:
            items.append(f'"trg_pred":{out["trg_pred"]:.10f}')
        if "d_coincident_pred" in out:
            items.append(f'"d_coincident_pred":{out["d_coincident_pred"]:.10f}')
        if "d_coincident_area" in out:
            items.append(f'"d_coincident_area":{out["d_coincident_area"]:.10f}')
        if "fit_loss" in out:
            items.append(f'"fit_loss":{out["fit_loss"]:.10f}')
        if d_meas is not None:
            items.append(f'"d_coincident_measured":{d_meas:.10f}')
            if "d_coincident_pred" in out:
                items.append(f'"d_coincident_pred_error":{(out["d_coincident_pred"]-d_meas):.10f}')
        print("{" + ",".join(items) + "}")
        return

    print(f"Mode:                          {out.get('mode','unknown')}")
    print(f"Estimated tr0:                 {out['tr0']:.10f}")
    print(f"Estimated dtr:                 {out['dtr']:.10f}")
    if "tr_max" in out:
        print(f"Estimated tr_max:              {out['tr_max']:.10f}")
    if "k_max" in out:
        print(f"Estimated k_max:               {out['k_max']:.6f}")
    if "k_coincident" in out:
        print(f"Estimated k_coincident:        {out['k_coincident']:.6f}")
    if "trg_pred" in out:
        print(f"Coincidence trg (predicted):   {out['trg_pred']:.10f}")
    if "d_coincident_pred" in out:
        print(f"d_coincident (model):          {out['d_coincident_pred']:.2f}")
    if "d_coincident_area" in out:
        print(f"d_coincident (area-based):     {out['d_coincident_area']:.2f}")
    if "area_frac" in out:
        print(f"Area fraction to coincidence:  {out['area_frac']:.6f}")
    if "fit_loss" in out:
        print(f"Fit loss:                      {out['fit_loss']:.10f}")
    if "fit_loss_tr" in out:
        print(f"Fit loss (constant-tr):        {out['fit_loss_tr']:.10f}")
    if "fit_loss_data" in out:
        print(f"Fit loss (constant-data):      {out['fit_loss_data']:.10f}")
    if "loss_combine" in out:
        print(f"Hybrid loss combine:           {out['loss_combine']}")
    if "radius_fit_mode" in out:
        print(f"Radius fit mode:               {out['radius_fit_mode']}")
        print(f"Fitted radius min:             {out['radius_min_fit']:.6f}")
        print(f"Fitted radius max:             {out['radius_max_fit']:.6f}")
    if "byte_offset_fit" in out:
        print(f"Fitted byte offset:            {out['byte_offset_fit']:.2f}")
    if "ring_assignments" in out:
        print("Ring assignments:")
        for item in out["ring_assignments"]:
            fit = item.get("ratio_fit")
            resid = item.get("residual")
            if fit is None:
                print(
                    f"  r={item['radius']:.6f} lobes={item['lobes']} ratio={item['p']}/{item['q']} "
                    f"({item['ratio']:.6f})"
                )
            else:
                print(
                    f"  r={item['radius']:.6f} lobes={item['lobes']} ratio={item['p']}/{item['q']} "
                    f"({item['ratio']:.6f}) fit={fit:.6f} resid={resid:+.6e}"
                )
    if d_meas is not None:
        if "d_coincident_pred" in out:
            print(f"d_coincident (measured):       {d_meas:.2f}")
            print(f"Model - measured residual:     {out['d_coincident_pred'] - d_meas:.2f}")
    if "data_points" in out:
        print("Data points:")
        for item in out["data_points"]:
            print(
                f"  bytes={item['bytes']:.0f} r_obs={item['radius_obs']:.6f} "
                f"r_fit={item['radius_pred']:.6f} resid={item['residual']:+.6e}"
            )
    if "rings_points_used" in out:
        print(f"Hybrid rings points used:      {out['rings_points_used']}")
    if "data_points_used" in out:
        print(f"Hybrid data points used:       {out['data_points_used']}")
    if "rings_scale_mean" in out:
        print(f"Hybrid ring mean scale:        {out['rings_scale_mean']:.6f}")
    if "data_scale_mean" in out:
        print(f"Hybrid data mean scale:        {out['data_scale_mean']:.6f}")


if __name__ == "__main__":
    main()
