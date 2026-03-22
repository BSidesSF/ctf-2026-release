#!/usr/bin/env python3
"""Approximate visual decode of a CDDA track into a 1024x1024 grayscale PNG.

Process:
1) Emulate CIRC byte permutation (inverse of png_to_cdda's inverse-CIRC mapping).
2) Map each inferred on-disc byte index to polar coordinates using tr0/dtr/r0 geometry.
3) Project to 2D pixels and accumulate:
   - total samples landing in each pixel
   - white samples landing in each pixel
4) Output grayscale image where pixel = 255 * white/total.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Tuple

import numpy as np
from PIL import Image

D = 4
DELAYS = np.array(
    [
        -24 * (3),
        -24 * (1 * D + 2) + 1,
        8 - 24 * (2 * D + 3),
        8 - 24 * (3 * D + 2) + 1,
        16 - 24 * (4 * D + 3),
        16 - 24 * (5 * D + 2) + 1,
        2 - 24 * (6 * D + 3),
        2 - 24 * (7 * D + 2) + 1,
        10 - 24 * (8 * D + 3),
        10 - 24 * (9 * D + 2) + 1,
        18 - 24 * (10 * D + 3),
        18 - 24 * (11 * D + 2) + 1,
        4 - 24 * (16 * D + 1),
        4 - 24 * (17 * D) + 1,
        12 - 24 * (18 * D + 1),
        12 - 24 * (19 * D) + 1,
        20 - 24 * (20 * D + 1),
        20 - 24 * (21 * D) + 1,
        6 - 24 * (22 * D + 1),
        6 - 24 * (23 * D) + 1,
        14 - 24 * (24 * D + 1),
        14 - 24 * (25 * D) + 1,
        22 - 24 * (26 * D + 1),
        22 - 24 * (27 * D) + 1,
    ],
    dtype=np.int64,
)
RING_FRAMES = 28 * D
RING_SIZE = 24 * RING_FRAMES
PERIOD = RING_SIZE


def build_circ_offset_lut() -> np.ndarray:
    """Return delta LUT where audio_idx = disc_idx + delta[disc_idx % PERIOD]."""
    n_sim = PERIOD * 8
    ring = np.full(RING_SIZE, -1, dtype=np.int64)
    nh = RING_FRAMES - 1
    pinf = 0

    out_m = []
    out_n = []
    m = 0

    for n in range(n_sim):
        widx = (nh * 24 + int(DELAYS[pinf])) % RING_SIZE
        ring[widx] = n
        pinf += 1
        if pinf >= 24:
            pinf = 0
            nh = (nh + 1) % RING_FRAMES
            base = nh * 24
            for i in range(24):
                src = int(ring[(base + i) % RING_SIZE])
                if src >= 0:
                    out_m.append(m)
                    out_n.append(src)
                m += 1

    out_m = np.array(out_m, dtype=np.int64)
    out_n = np.array(out_n, dtype=np.int64)

    # Use the stabilized region to derive periodic mapping by disc index modulo PERIOD.
    stable = out_n >= (PERIOD * 2)
    out_m = out_m[stable]
    out_n = out_n[stable]

    lut = np.full(PERIOD, -1, dtype=np.int64)
    for mm, nn in zip(out_m, out_n):
        r = int(nn % PERIOD)
        d = int(mm - nn)
        if lut[r] == -1:
            lut[r] = d
        elif lut[r] != d:
            raise RuntimeError(f"Inconsistent CIRC LUT at residue {r}: {lut[r]} vs {d}")

    if np.any(lut < 0):
        missing = np.where(lut < 0)[0]
        raise RuntimeError(f"Incomplete CIRC LUT, missing residues: {missing[:8]}...")
    return lut


def parse_efm_reflectivity(path: Path) -> np.ndarray:
    """Return per-byte reflectivity estimate in [0,1] from EFM transition density."""
    pattern = re.compile(r"^\s*(\d+)\s+([01]{8})\s+([01]{14})\s*$")
    transitions = np.full(256, -1, dtype=np.int32)
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            m = pattern.match(line)
            if not m:
                continue
            dec, bstr, efm = m.groups()
            b_dec = int(dec)
            b_bin = int(bstr, 2)
            if b_dec != b_bin:
                raise ValueError(f"EFM row mismatch: {line.strip()}")
            t = sum(1 for a, b in zip(efm, efm[1:]) if a != b)
            transitions[b_dec] = t
    if np.any(transitions < 0):
        raise ValueError("efm.txt does not contain 256 valid rows")
    t_min = int(transitions.min())
    t_max = int(transitions.max())
    if t_max == t_min:
        return np.ones(256, dtype=np.float32)
    # Fewer transitions => fewer pit/land boundaries => more reflective (whiter).
    refl = 1.0 - ((transitions - t_min) / float(t_max - t_min))
    return refl.astype(np.float32)


def render_image(counts: np.ndarray, reflect_sums: np.ndarray, img_size: int) -> np.ndarray:
    img = np.zeros(img_size * img_size, dtype=np.uint8)
    valid = counts > 0
    if np.any(valid):
        vals = np.clip(reflect_sums[valid] / counts[valid], 0.0, 1.0)
        img[valid] = np.rint(vals * 255.0).astype(np.uint8)
    return img.reshape((img_size, img_size))


def snapshot_path(output_png: Path, radius_mm: float) -> Path:
    suffix = output_png.suffix if output_png.suffix else ".png"
    return output_png.with_name(f"{output_png.stem}_r{radius_mm:04.1f}{suffix}")


def accumulate_pixel_hits(
    counts: np.ndarray,
    reflect_sums: np.ndarray,
    audio: np.memmap,
    circ_lut: np.ndarray,
    reflectivity: np.ndarray,
    n_idx: np.ndarray,
    alpha: np.ndarray,
    radius_mm: float,
    outer_radius_mm: float,
    img_size: int,
) -> int:
    if n_idx.size == 0:
        return 0

    delta = circ_lut[np.mod(n_idx, PERIOD)]
    m_idx = n_idx + delta
    valid = (m_idx >= 0) & (m_idx < audio.shape[0])
    if not np.any(valid):
        return 0

    n_idx = n_idx[valid]
    alpha = alpha[valid]
    m_idx = m_idx[valid]

    vals = audio[m_idx]
    refl_vals = reflectivity[vals]

    c = (img_size - 1) / 2.0
    ri = (img_size / 2.0) * (radius_mm / outer_radius_mm)
    x = np.rint(c + ri * np.cos(alpha)).astype(np.int32)
    y = np.rint(c + ri * np.sin(alpha)).astype(np.int32)

    in_bounds = (x >= 0) & (x < img_size) & (y >= 0) & (y < img_size)
    if not np.any(in_bounds):
        return 0

    idx = y[in_bounds] * img_size + x[in_bounds]
    refl_vals = refl_vals[in_bounds]

    counts += np.bincount(idx, minlength=counts.size).astype(np.uint64)
    reflect_sums += np.bincount(idx, weights=refl_vals, minlength=reflect_sums.size).astype(np.float64)

    return int(idx.size)


def decode_to_image(
    input_cdda: Path,
    output_png: Path,
    efm_path: Path,
    img_size: int,
    stride: int,
    max_bytes: int,
    tr0: float,
    dtr: float,
    r0: float,
    outer_radius_mm: float,
) -> Tuple[int, int]:
    audio = np.memmap(input_cdda, mode="r", dtype=np.uint8)
    n_audio = int(audio.shape[0])
    if max_bytes > 0:
        n_audio = min(n_audio, max_bytes)

    circ_lut = build_circ_offset_lut()
    reflectivity = parse_efm_reflectivity(efm_path)

    counts = np.zeros(img_size * img_size, dtype=np.uint64)
    reflect_sums = np.zeros(img_size * img_size, dtype=np.float64)

    tr = tr0
    r = r0
    dr = dtr * r0 / tr0
    c_acc = 0.0
    ic = 0
    n_cursor = 0
    sampled = 0
    next_snapshot_mm = float(int(r0) + 1)

    while n_cursor < n_audio:
        itr = max(1, int(tr))
        regular_end = min(n_audio, n_cursor + itr)
        n_regular = np.arange(n_cursor, regular_end, dtype=np.int64)
        if stride > 1:
            n_regular = n_regular[n_regular % stride == 0]

        if n_regular.size > 0:
            # alpha = 2*pi*i/itr where i = n - n_cursor
            i_regular = n_regular - n_cursor
            alpha_regular = (2.0 * np.pi * i_regular) / float(itr)
            sampled += accumulate_pixel_hits(
                counts=counts,
                reflect_sums=reflect_sums,
                audio=audio,
                circ_lut=circ_lut,
                reflectivity=reflectivity,
                n_idx=n_regular,
                alpha=alpha_regular,
                radius_mm=r,
                outer_radius_mm=outer_radius_mm,
                img_size=img_size,
            )

        n_cursor += itr
        c_acc += tr
        ic += itr

        filler = max(0, int(c_acc) - ic)
        if filler > 0:
            fill_end = min(n_audio, n_cursor + filler)
            n_fill = np.arange(n_cursor, fill_end, dtype=np.int64)
            if stride > 1:
                n_fill = n_fill[n_fill % stride == 0]
            if n_fill.size > 0:
                alpha_last = np.full(n_fill.shape, (2.0 * np.pi * (itr - 1)) / float(itr), dtype=np.float64)
                sampled += accumulate_pixel_hits(
                    counts=counts,
                    reflect_sums=reflect_sums,
                    audio=audio,
                    circ_lut=circ_lut,
                    reflectivity=reflectivity,
                    n_idx=n_fill,
                    alpha=alpha_last,
                    radius_mm=r,
                    outer_radius_mm=outer_radius_mm,
                    img_size=img_size,
                )
            actual_fill = fill_end - n_cursor
            n_cursor = fill_end
            ic += actual_fill

        tr += dtr
        r += dr

        while r >= next_snapshot_mm:
            img = render_image(counts=counts, reflect_sums=reflect_sums, img_size=img_size)
            snap = snapshot_path(output_png, next_snapshot_mm)
            Image.fromarray(img).save(snap)
            pct = 100.0 * (min(n_cursor, n_audio) / n_audio) if n_audio else 100.0
            print(f"Progress: radius={next_snapshot_mm:.1f}mm, done={pct:.2f}%, wrote={snap}")
            next_snapshot_mm += 1.0

    img = render_image(counts=counts, reflect_sums=reflect_sums, img_size=img_size)

    Image.fromarray(img).save(output_png)
    return sampled, int((counts > 0).sum())


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Approximate CDDA->PNG visual decode")
    p.add_argument("input", type=Path, help="Input raw CDDA file")
    p.add_argument("output", type=Path, help="Output PNG (grayscale)")
    p.add_argument("--efm", type=Path, default=Path("efm.txt"), help="Path to efm.txt for reflectivity weighting")
    p.add_argument("--size", type=int, default=1024, help="Output image size (default 1024)")
    p.add_argument("--stride", type=int, default=1, help="Decode every Nth inferred disc byte (1=all, slower)")
    p.add_argument("--max-bytes", type=int, default=0, help="Optional limit on input bytes to process (0=all)")
    p.add_argument("--tr0", type=float, default=22951.52052, help="Initial bytes-per-turn")
    p.add_argument("--dtr", type=float, default=1.3865961805, help="Bytes-per-turn increment per revolution")
    p.add_argument("--r0", type=float, default=24.5, help="Start radius in mm")
    p.add_argument("--outer-radius", type=float, default=57.5, help="Outer radius in mm")
    return p


def main() -> None:
    args = build_parser().parse_args()
    if args.size <= 0:
        raise SystemExit("--size must be > 0")
    if args.stride <= 0:
        raise SystemExit("--stride must be > 0")
    if args.max_bytes < 0:
        raise SystemExit("--max-bytes must be >= 0")

    sampled, covered = decode_to_image(
        input_cdda=args.input,
        output_png=args.output,
        efm_path=args.efm,
        img_size=args.size,
        stride=args.stride,
        max_bytes=args.max_bytes,
        tr0=args.tr0,
        dtr=args.dtr,
        r0=args.r0,
        outer_radius_mm=args.outer_radius,
    )
    print(f"Sampled bytes: {sampled}")
    print(f"Pixels with samples: {covered}")
    print(f"Wrote: {args.output}")


if __name__ == "__main__":
    main()
