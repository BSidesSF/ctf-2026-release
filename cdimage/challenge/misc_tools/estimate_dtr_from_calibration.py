#!/usr/bin/env python3
"""Estimate best dtr from radial-line sweep calibration measurements.

Model:
- f = (r_sharp - r_start) / (r_outer - r_start)
- dtr_best = dtr_base * s_best

For sweep shape:
- linear:
  s(u) = s_start + (s_end - s_start) * u
  s_best = mean(s, 0..f) = s_start + 0.5 * (s_end - s_start) * f
- cumulative-linearized:
  s(u) = s_start + (s_end - s_start) * (2.5u - 1.5u^2)
  s_best = mean(s, 0..f) = s_start + (s_end - s_start) * (1.25f - 0.5f^2)
"""

from __future__ import annotations

import argparse
import sys


def _ask_float(prompt: str) -> float:
    while True:
        try:
            return float(input(prompt).strip())
        except ValueError:
            print("Please enter a valid number.")


def _ask_float_default(prompt: str, default: float) -> float:
    while True:
        s = input(f"{prompt} [{default}]: ").strip()
        if s == "":
            return float(default)
        try:
            return float(s)
        except ValueError:
            print("Please enter a valid number.")


def estimate_dtr(
    r_start: float,
    r_sharp: float,
    r_outer: float,
    dtr_base: float,
    s_start: float,
    s_end: float,
    sweep_shape: str,
) -> tuple[float, float, float]:
    if r_outer <= r_start:
        raise ValueError("r_outer must be greater than r_start")
    if r_sharp < r_start or r_sharp > r_outer:
        raise ValueError("r_sharp must be between r_start and r_outer")

    f = (r_sharp - r_start) / (r_outer - r_start)
    delta = s_end - s_start
    if sweep_shape == "linear":
        s_best = s_start + 0.5 * delta * f
    elif sweep_shape == "cumulative-linearized":
        s_best = s_start + delta * ((1.25 * f) - (0.5 * f * f))
    else:
        raise ValueError(f"unsupported sweep_shape: {sweep_shape}")
    dtr_best = dtr_base * s_best
    return f, s_best, dtr_best


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Estimate best dtr from radial calibration image measurements")
    p.add_argument("--r-start", type=float, help="Inner writable radius in image pixels")
    p.add_argument("--r-sharp", type=float, help="Radius where line appears sharpest in image pixels")
    p.add_argument("--r-outer", type=float, help="Outer writable radius in image pixels")
    p.add_argument("--dtr-base", type=float, default=1.3865961805, help="Base dtr used during sweep generation")
    p.add_argument("--s-start", type=float, default=0.995, help="Sweep scale at inner radius")
    p.add_argument("--s-end", type=float, default=1.005, help="Sweep scale at outer radius")
    p.add_argument(
        "--sweep-shape",
        choices=("linear", "cumulative-linearized"),
        default="linear",
        help="Sweep shape used during generation",
    )
    p.add_argument("--json", action="store_true", help="Print machine-readable single-line output")
    return p


def main() -> None:
    args = build_parser().parse_args()
    argv = sys.argv

    r_start = args.r_start if args.r_start is not None else _ask_float("Inner radius (pixels): ")
    r_sharp = args.r_sharp if args.r_sharp is not None else _ask_float("Sharp radius (pixels): ")
    r_outer = args.r_outer if args.r_outer is not None else _ask_float("Outer radius (pixels): ")
    dtr_base = args.dtr_base if "--dtr-base" in argv else _ask_float_default("Base dtr", args.dtr_base)
    s_start = args.s_start if "--s-start" in argv else _ask_float_default("Sweep start scale", args.s_start)
    s_end = args.s_end if "--s-end" in argv else _ask_float_default("Sweep end scale", args.s_end)
    sweep_shape = args.sweep_shape if "--sweep-shape" in argv else input(
        f"Sweep shape [{args.sweep_shape}] (linear/cumulative-linearized): "
    ).strip()
    if sweep_shape == "":
        sweep_shape = args.sweep_shape
    if sweep_shape not in ("linear", "cumulative-linearized"):
        raise SystemExit("sweep shape must be 'linear' or 'cumulative-linearized'")

    f, s_best, dtr_best = estimate_dtr(
        r_start=r_start,
        r_sharp=r_sharp,
        r_outer=r_outer,
        dtr_base=dtr_base,
        s_start=s_start,
        s_end=s_end,
        sweep_shape=sweep_shape,
    )

    if args.json:
        print(
            "{"
            f"\"f\":{f:.10f},"
            f"\"s_best\":{s_best:.10f},"
            f"\"dtr_best\":{dtr_best:.10f}"
            "}"
        )
        return

    print(f"Normalized annulus fraction f: {f:.6f}")
    print(f"Sweep shape:                    {sweep_shape}")
    print(f"Best equivalent dtr scale:      {s_best:.9f}")
    print(f"Estimated best dtr:             {dtr_best:.10f}")


if __name__ == "__main__":
    main()
