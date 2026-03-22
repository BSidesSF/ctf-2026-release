#!/usr/bin/env python3
"""Generate a raw CD-DA track from a black/white PNG, targeting visible CD reflectivity.

Pipeline:
1) Parse EFM table and choose bytes with min/max pit activity (unless overridden).
2) Sample a PNG in polar coordinates along the spiral byte stream.
3) Apply inverse CIRC placement (ported from cdimage/converter.h/cpp delays table https://github.com/arduinocelentano/cdimage).
4) Write raw 2352-byte-sector CDDA payload stream.
"""

from __future__ import annotations

import argparse
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Iterable, Tuple

from PIL import Image

D = 4
DELAYS = [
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
]
RING_FRAMES = 28 * D
RING_SIZE = 24 * RING_FRAMES
DECIMAL_MB = 1_000_000


@dataclass(frozen=True)
class EFMCode:
    byte: int
    codeword: str
    ones: int
    transitions: int


@dataclass(frozen=True)
class BinaryImage:
    width: int
    height: int
    cx: float
    cy: float
    vis_r: float
    mask: bytes


def parse_efm_table(path: Path) -> Dict[int, EFMCode]:
    pattern = re.compile(r"^\s*(\d+)\s+([01]{8})\s+([01]{14})\s*$")
    table: Dict[int, EFMCode] = {}
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            m = pattern.match(line)
            if not m:
                continue
            dec, bstr, efm = m.groups()
            dec_v = int(dec)
            byte_v = int(bstr, 2)
            if dec_v != byte_v:
                raise ValueError(f"EFM row mismatch: {line.strip()}")
            ones = efm.count("1")
            transitions = sum(1 for a, b in zip(efm, efm[1:]) if a != b)
            table[byte_v] = EFMCode(byte=byte_v, codeword=efm, ones=ones, transitions=transitions)
    if len(table) != 256:
        raise ValueError(f"Expected 256 EFM entries, got {len(table)}")
    return table


def choose_black_white_bytes(table: Dict[int, EFMCode], cdr: bool = False) -> Tuple[int, int]:
    if cdr:
        # CD-R: maximize ones for white and minimize ones for black.
        white = max(table.values(), key=lambda e: (e.ones, e.transitions, -e.byte)).byte
        black = min(table.values(), key=lambda e: (e.ones, e.transitions, e.byte)).byte
        return white, black
    # Fewer ones => fewer NRZI transitions (fewer pits) => usually more reflective.
    white = min(table.values(), key=lambda e: (e.ones, e.transitions, e.byte)).byte
    black = max(table.values(), key=lambda e: (e.ones, e.transitions, -e.byte)).byte
    return white, black


class InverseCIRC:
    """Inverse placement matching cdimage converter's ad()/n2m() logic."""

    def __init__(self, fill: int = 0):
        self.intseq = bytearray([fill] * RING_SIZE)
        self.nh = RING_FRAMES - 1
        self.pinf = 0

    def _n2m(self, n: int) -> int:
        idx = self.nh * 24 + n
        idx %= RING_SIZE
        return idx

    def push(self, b: int) -> bytes:
        self.intseq[self._n2m(DELAYS[self.pinf])] = b
        self.pinf += 1
        if self.pinf < 24:
            return b""
        self.pinf = 0
        self.nh += 1
        if self.nh >= RING_FRAMES:
            self.nh = 0
        out = bytearray(24)
        for i in range(24):
            out[i] = self.intseq[self._n2m(i)]
        return bytes(out)


def load_bw_image(path: Path, threshold: int = 127, invert: bool = False) -> BinaryImage:
    img = Image.open(path).convert("L")
    w, h = img.size
    gray = img.tobytes()
    if invert:
        mask = bytes(1 if p < threshold else 0 for p in gray)
    else:
        mask = bytes(1 if p >= threshold else 0 for p in gray)
    return BinaryImage(
        width=w,
        height=h,
        cx=(w - 1) / 2.0,
        cy=(h - 1) / 2.0,
        vis_r=min(w, h) / 2.0,
        mask=mask,
    )


def make_image_sampler(
    img: BinaryImage,
    cd_outer_radius_mm: float,
    white_byte: int,
    black_byte: int,
) -> Callable[[float, float], int]:
    w = img.width
    h = img.height
    cx = img.cx
    cy = img.cy
    vis_r = img.vis_r
    mask = img.mask

    def sampler(alpha: float, radius_mm: float) -> int:
        ri = vis_r * (radius_mm / cd_outer_radius_mm)
        x = int(round(cx + ri * math.cos(alpha)))
        y = int(round(cy + ri * math.sin(alpha)))
        if x < 0 or x >= w or y < 0 or y >= h:
            return white_byte
        is_white = mask[y * w + x] == 1
        return white_byte if is_white else black_byte

    return sampler


def make_calibration_sampler(
    r0: float,
    cd_outer_radius_mm: float,
    white_byte: int,
    black_byte: int,
    invert: bool,
    radial_bands: int,
    angular_sectors: int,
) -> Callable[[float, float], int]:
    if radial_bands < 2:
        raise ValueError("radial_bands must be >= 2")
    if angular_sectors < 2:
        raise ValueError("angular_sectors must be >= 2")

    span = cd_outer_radius_mm - r0

    def sampler(alpha: float, radius_mm: float) -> int:
        rn = (radius_mm - r0) / span
        if rn < 0.0:
            rn = 0.0
        if rn > 0.999999:
            rn = 0.999999
        ring = int(rn * radial_bands)
        a = alpha % (2.0 * math.pi)
        sector = int((a / (2.0 * math.pi)) * angular_sectors)
        # Checkerboard in polar coordinates plus a white fiducial radial line.
        is_white = ((ring + sector) & 1) == 0
        if sector == 0:
            is_white = True
        if invert:
            is_white = not is_white
        return white_byte if is_white else black_byte

    return sampler


def make_radial_line_sampler(
    white_byte: int,
    black_byte: int,
    invert: bool,
    line_angle_deg: float,
    line_width_mm: float,
) -> Callable[[float, float], int]:
    if line_width_mm <= 0:
        raise ValueError("line_width_mm must be > 0")

    line_angle = math.radians(line_angle_deg)
    half_width = 0.5 * line_width_mm

    def sampler(alpha: float, radius_mm: float) -> int:
        # Use arc-length distance to keep approximately constant visible line width in mm.
        da = (alpha - line_angle + math.pi) % (2.0 * math.pi) - math.pi
        arc_dist = abs(da) * max(radius_mm, 1e-9)
        is_white = arc_dist <= half_width
        if invert:
            is_white = not is_white
        return white_byte if is_white else black_byte

    return sampler


def make_spokes_sampler(
    white_byte: int,
    black_byte: int,
    invert: bool,
    spokes: int,
    spoke_angle_deg: float,
    spoke_width_mm: float,
) -> Callable[[float, float], int]:
    if spokes < 1:
        raise ValueError("spokes must be >= 1")
    if spoke_width_mm <= 0:
        raise ValueError("spoke_width_mm must be > 0")

    angle0 = math.radians(spoke_angle_deg)
    step = (2.0 * math.pi) / float(spokes)
    half_step = 0.5 * step
    half_width = 0.5 * spoke_width_mm

    def sampler(alpha: float, radius_mm: float) -> int:
        da = (alpha - angle0 + half_step) % step - half_step
        arc_dist = abs(da) * max(radius_mm, 1e-9)
        is_white = arc_dist <= half_width
        if invert:
            is_white = not is_white
        return white_byte if is_white else black_byte

    return sampler


def make_fiducial_12_sampler(
    r0: float,
    outer_radius_mm: float,
    white_byte: int,
    black_byte: int,
    invert: bool,
    dot_diameter_mm: float,
    ring_fracs: Tuple[float, float, float],
    spoke_angles_deg: Tuple[float, float, float, float],
) -> Callable[[float, float], int]:
    if dot_diameter_mm <= 0:
        raise ValueError("dot_diameter_mm must be > 0")
    for f in ring_fracs:
        if f <= 0.0 or f >= 1.0:
            raise ValueError("ring_fracs must be in (0,1)")

    span = outer_radius_mm - r0
    half_dot = 0.5 * dot_diameter_mm
    ring_mm = tuple(r0 + span * f for f in ring_fracs)
    spoke_rad = tuple(math.radians(a) for a in spoke_angles_deg)

    def sampler(alpha: float, radius_mm: float) -> int:
        is_white = False
        for rr in ring_mm:
            dr = abs(radius_mm - rr)
            if dr > half_dot:
                continue
            for aa in spoke_rad:
                da = (alpha - aa + math.pi) % (2.0 * math.pi) - math.pi
                arc = abs(da) * max(radius_mm, 1e-9)
                dist = math.hypot(dr, arc)
                if dist <= half_dot:
                    is_white = True
                    break
            if is_white:
                break
        if invert:
            is_white = not is_white
        return white_byte if is_white else black_byte

    return sampler


def make_line_rings_sampler(
    r0: float,
    outer_radius_mm: float,
    white_byte: int,
    black_byte: int,
    invert: bool,
    line_angle_deg: float,
    line_width_mm: float,
    ring_fracs: Tuple[float, ...],
    ring_width_mm: float,
) -> Callable[[float, float], int]:
    if line_width_mm <= 0 or ring_width_mm <= 0:
        raise ValueError("line_width_mm and ring_width_mm must be > 0")
    span = outer_radius_mm - r0
    line_angle = math.radians(line_angle_deg)
    half_line = 0.5 * line_width_mm
    half_ring = 0.5 * ring_width_mm
    ring_mm = tuple(r0 + span * f for f in ring_fracs)

    def sampler(alpha: float, radius_mm: float) -> int:
        da = (alpha - line_angle + math.pi) % (2.0 * math.pi) - math.pi
        on_line = abs(da) * max(radius_mm, 1e-9) <= half_line
        on_ring = any(abs(radius_mm - rr) <= half_ring for rr in ring_mm)
        is_white = on_line or on_ring
        if invert:
            is_white = not is_white
        return white_byte if is_white else black_byte

    return sampler


def make_discrete_tr0_regions_line_sampler(
    r0: float,
    outer_radius_mm: float,
    tr0_base: float,
    dtr: float,
    white_byte: int,
    black_byte: int,
    invert: bool,
    line_angle_deg: float,
    line_width_mm: float,
    regions: int,
    tr0_scale_start: float,
    tr0_scale_end: float,
) -> Callable[[float, float], int]:
    if line_width_mm <= 0:
        raise ValueError("line_width_mm must be > 0")
    if regions < 2:
        raise ValueError("regions must be >= 2")

    span = max(outer_radius_mm - r0, 1e-9)
    line_angle = math.radians(line_angle_deg)
    half_width = 0.5 * line_width_mm
    tr0_vals = [
        tr0_base
        * (tr0_scale_start + (tr0_scale_end - tr0_scale_start) * (i / float(regions - 1)))
        for i in range(regions)
    ]
    byte_index = -1

    def theta_from_byte(n: int, tr0_v: float) -> float:
        # Solve bytes_before_turn(tr0_v, dtr, t) ~= n for real t.
        a = 0.5 * dtr
        b = tr0_v - 0.5 * dtr
        c = -float(n)
        disc = b * b - 4.0 * a * c
        if disc < 0.0:
            disc = 0.0
        t = (-b + math.sqrt(disc)) / (2.0 * a)
        t0 = int(math.floor(t))
        tr_turn = tr0_v + dtr * t0
        b0 = tr0_v * t0 + 0.5 * dtr * t0 * (t0 - 1.0)
        frac = ((n - b0) / tr_turn) if tr_turn > 0 else 0.0
        frac %= 1.0
        return frac * (2.0 * math.pi)

    def sampler(_alpha: float, radius_mm: float) -> int:
        nonlocal byte_index
        byte_index += 1

        rn = (radius_mm - r0) / span
        if rn < 0.0:
            rn = 0.0
        if rn >= 1.0:
            ridx = regions - 1
        else:
            ridx = int(rn * regions)
        tr0_v = tr0_vals[ridx]
        theta_v = theta_from_byte(byte_index, tr0_v)

        da = (theta_v - line_angle + math.pi) % (2.0 * math.pi) - math.pi
        arc_dist = abs(da) * max(radius_mm, 1e-9)
        is_white = arc_dist <= half_width
        if invert:
            is_white = not is_white
        return white_byte if is_white else black_byte

    return sampler


def generate_desired_disc_bytes(
    sampler: Callable[[float, float], int],
    n_bytes: int,
    tr0: float,
    dtr: float,
    r0: float,
    outer_radius_mm: float,
    dtr_sweep_start: float,
    dtr_sweep_end: float,
    dtr_sweep_shape: str,
    tr0_sweep_start: float,
    tr0_sweep_end: float,
    tr0_sweep_shape: str,
) -> Iterable[int]:
    """Port of converter.cpp geometry stepping (without grayscale dithering)."""
    tr = tr0
    r = r0

    produced = 0
    c = 0.0
    ic = 0
    # Start with sampler output at the initial radius.
    z_last = sampler(0.0, r0)

    while produced < n_bytes:
        span = max(outer_radius_mm - r0, 1e-9)
        rn = (r - r0) / span
        if rn < 0.0:
            rn = 0.0
        if rn > 1.0:
            rn = 1.0

        if tr0_sweep_shape == "linear":
            tr0_scale = tr0_sweep_start + (tr0_sweep_end - tr0_sweep_start) * rn
        elif tr0_sweep_shape == "cumulative-linearized":
            delta_t = tr0_sweep_end - tr0_sweep_start
            tr0_scale = tr0_sweep_start + delta_t * ((2.5 * rn) - (1.5 * rn * rn))
        else:
            raise ValueError(f"unsupported tr0_sweep_shape: {tr0_sweep_shape}")
        if dtr_sweep_shape == "linear":
            dtr_scale = dtr_sweep_start + (dtr_sweep_end - dtr_sweep_start) * rn
        elif dtr_sweep_shape == "cumulative-linearized":
            delta = dtr_sweep_end - dtr_sweep_start
            dtr_scale = dtr_sweep_start + delta * ((2.5 * rn) - (1.5 * rn * rn))
        else:
            raise ValueError(f"unsupported dtr_sweep_shape: {dtr_sweep_shape}")

        tr_eff = tr * tr0_scale
        itr = max(1, int(tr_eff))
        for i in range(itr):
            if produced >= n_bytes:
                break
            alpha = 2.0 * math.pi * i / itr
            z_last = sampler(alpha, r)
            yield z_last
            produced += 1

        c += tr_eff
        ic += itr
        while int(c) > ic and produced < n_bytes:
            yield z_last
            produced += 1
            ic += 1

        dtr_eff = dtr * dtr_scale
        tr0_eff = tr0 * tr0_scale
        dr_eff = dtr_eff * r0 / tr0_eff
        tr += dtr_eff
        r += dr_eff


def generate_constant_data_pattern_bytes(
    n_bytes: int,
    white_byte: int,
    black_byte: int,
    centers_mb: Tuple[float, ...],
    band_half_width_mb: float,
    center_gap_mb: float,
) -> Iterable[int]:
    if band_half_width_mb <= 0:
        raise ValueError("band_half_width_mb must be > 0")
    if center_gap_mb < 0:
        raise ValueError("center_gap_mb must be >= 0")
    if center_gap_mb >= (2.0 * band_half_width_mb):
        raise ValueError("center_gap_mb must be smaller than full band width")

    centers = tuple(int(round(v * DECIMAL_MB)) for v in centers_mb)
    half_w = int(round(band_half_width_mb * DECIMAL_MB))
    half_gap = int(round(0.5 * center_gap_mb * DECIMAL_MB))

    for idx in range(n_bytes):
        is_white = False
        for c in centers:
            d = abs(idx - c)
            if half_gap <= d <= half_w:
                is_white = True
                break
        yield white_byte if is_white else black_byte


def write_cdda_from_byte_iter(
    output_path: Path,
    byte_iter: Iterable[int],
    target_bytes: int,
    white_byte: int,
    black_byte: int,
) -> Tuple[int, int]:
    circ = InverseCIRC(fill=white_byte)

    produced = 0
    white_count = 0
    black_count = 0
    with output_path.open("wb") as out:
        for b in byte_iter:
            if produced >= target_bytes:
                break
            if b == white_byte:
                white_count += 1
            elif b == black_byte:
                black_count += 1
            chunk = circ.push(b)
            if not chunk:
                continue
            remain = target_bytes - produced
            if remain <= 0:
                break
            if len(chunk) > remain:
                chunk = chunk[:remain]
            out.write(chunk)
            produced += len(chunk)
    return white_count, black_count


def generate_cdda(
    output_path: Path,
    n_seconds: int,
    white_byte: int,
    black_byte: int,
    sampler: Callable[[float, float], int],
    tr0: float,
    dtr: float,
    r0: float,
    outer_radius_mm: float,
    dtr_sweep_start: float,
    dtr_sweep_end: float,
    dtr_sweep_shape: str,
    tr0_sweep_start: float,
    tr0_sweep_end: float,
    tr0_sweep_shape: str,
) -> Tuple[int, int]:
    bytes_per_second = 44100 * 2 * 2
    target_bytes = n_seconds * bytes_per_second
    return write_cdda_from_byte_iter(
        output_path=output_path,
        byte_iter=generate_desired_disc_bytes(
            sampler=sampler,
            n_bytes=target_bytes,
            tr0=tr0,
            dtr=dtr,
            r0=r0,
            outer_radius_mm=outer_radius_mm,
            dtr_sweep_start=dtr_sweep_start,
            dtr_sweep_end=dtr_sweep_end,
            dtr_sweep_shape=dtr_sweep_shape,
            tr0_sweep_start=tr0_sweep_start,
            tr0_sweep_end=tr0_sweep_end,
            tr0_sweep_shape=tr0_sweep_shape,
        ),
        target_bytes=target_bytes,
        white_byte=white_byte,
        black_byte=black_byte,
    )


def parse_byte_arg(v: str) -> int:
    iv = int(v, 0)
    if not (0 <= iv <= 255):
        raise argparse.ArgumentTypeError("byte must be in range 0..255")
    return iv


def derive_constant_trg(tr0_guess_dtr: float, r0: float, rmax: float, total_bytes: int) -> Tuple[float, float, float]:
    """Bootstrap tr0/tr_max from a guessed dtr, then choose trg midpoint."""
    if tr0_guess_dtr <= 0:
        raise ValueError("dtr_guess must be > 0")
    if r0 <= 0 or rmax <= r0:
        raise ValueError("invalid radius range")
    if total_bytes <= 0:
        raise ValueError("total_bytes must be > 0")

    a = rmax / r0
    A = (a * a - 1.0) / (2.0 * tr0_guess_dtr)
    B = -0.5 * (a - 1.0)
    disc = B * B + 4.0 * A * total_bytes
    tr0_guess = (-B + math.sqrt(disc)) / (2.0 * A)
    tr_max_guess = a * tr0_guess
    trg = 0.5 * (tr0_guess + tr_max_guess)
    return trg, tr0_guess, tr_max_guess


def build_argparser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Convert a B/W PNG to raw CDDA for visible CD image burning")
    p.add_argument("image", type=Path, nargs="?", help="Input PNG path (required for --pattern image)")
    p.add_argument("output", type=Path, help="Output raw CDDA path (.cdr/.raw)")
    p.add_argument("--efm", type=Path, default=Path("efm.txt"), help="Path to efm.txt")
    p.add_argument(
        "--cdr",
        action="store_true",
        help="Use CD-R EFM auto-selection (white=max ones, black=min ones)",
    )
    p.add_argument("--minutes", type=float, default=74.0, help="Track length in minutes")
    p.add_argument(
        "--pattern",
        choices=(
            "image",
            "calibration",
            "radial-line-sweep",
            "spoke-tr0-sweep",
            "fiducial-12",
            "radial-line-rings",
            "radial-line-tr0-discrete",
            "constant-tr",
            "constant-data",
        ),
        default="image",
        help="Source pattern type",
    )
    p.add_argument("--threshold", type=int, default=127, help="B/W threshold (0..255)")
    p.add_argument("--invert", action="store_true", help="Invert black/white classification after thresholding")
    p.add_argument("--white-byte", type=parse_byte_arg, default=None, help="Override white byte (e.g. 0x10)")
    p.add_argument("--black-byte", type=parse_byte_arg, default=None, help="Override black byte (e.g. 0xAA)")
    p.add_argument("--radial-bands", type=int, default=20, help="Calibration pattern radial bands")
    p.add_argument("--angular-sectors", type=int, default=24, help="Calibration pattern angular sectors")
    p.add_argument("--line-angle-deg", type=float, default=0.0, help="Radial line center angle in degrees")
    p.add_argument("--line-width-mm", type=float, default=5.0, help="Radial line width in mm")
    p.add_argument("--dtr-guess", type=float, default=1.385, help="dtr guess used to derive trg for constant-tr mode")
    p.add_argument(
        "--data-centers-mb",
        type=str,
        default="100,200,300,400,500,600,700,800",
        help="Comma-separated decimal-MB centers for constant-data ring bands",
    )
    p.add_argument(
        "--data-band-half-width-mb",
        type=float,
        default=25.0,
        help="Half-width (MB) around each center for constant-data white bands",
    )
    p.add_argument(
        "--data-center-gap-mb",
        type=float,
        default=2.0,
        help="Black gap width (MB) centered on each constant-data center",
    )
    p.add_argument(
        "--dtr-sweep-start",
        type=float,
        default=1.0,
        help="Scale factor for dtr at inner radius (for sweep-based calibration)",
    )
    p.add_argument(
        "--dtr-sweep-end",
        type=float,
        default=1.0,
        help="Scale factor for dtr at outer radius (for sweep-based calibration)",
    )
    p.add_argument(
        "--dtr-sweep-shape",
        choices=("linear", "cumulative-linearized"),
        default="linear",
        help="Shape used for dtr sweep vs radius",
    )
    p.add_argument(
        "--tr0-sweep-start",
        type=float,
        default=1.0,
        help="Scale factor for tr0 at inner radius (for sweep-based calibration)",
    )
    p.add_argument(
        "--tr0-sweep-end",
        type=float,
        default=1.0,
        help="Scale factor for tr0 at outer radius (for sweep-based calibration)",
    )
    p.add_argument(
        "--tr0-sweep-shape",
        choices=("linear", "cumulative-linearized"),
        default="linear",
        help="Shape used for tr0 sweep vs radius",
    )
    p.add_argument("--spokes", type=int, default=12, help="Number of spokes for spoke-tr0-sweep mode")
    p.add_argument("--spoke-angle-deg", type=float, default=0.0, help="Spoke pattern rotation angle in degrees")
    p.add_argument("--spoke-width-mm", type=float, default=5.0, help="Spoke line width in mm")
    p.add_argument("--fiducial-dot-mm", type=float, default=3.0, help="Dot diameter for fiducial-12 mode")
    p.add_argument(
        "--fiducial-rings",
        type=str,
        default="0.2,0.55,0.9",
        help="Comma-separated annulus fractions for 3 fiducial rings",
    )
    p.add_argument(
        "--fiducial-angles",
        type=str,
        default="0,90,180,270",
        help="Comma-separated angles in degrees for 4 fiducial spokes",
    )
    p.add_argument(
        "--line-rings-fracs",
        type=str,
        default="0.15,0.32,0.50,0.68,0.85",
        help="Comma-separated annulus fractions for radial-line-rings mode",
    )
    p.add_argument("--line-rings-width-mm", type=float, default=1.8, help="Ring width in mm for radial-line-rings mode")
    p.add_argument("--tr0-discrete-regions", type=int, default=12, help="Number of annular tr0 regions")
    p.add_argument(
        "--tr0-discrete-start",
        type=float,
        default=0.998,
        help="Scale for first (inner) region tr0 relative to --tr0",
    )
    p.add_argument(
        "--tr0-discrete-end",
        type=float,
        default=1.002,
        help="Scale for last (outer) region tr0 relative to --tr0",
    )

    # Geometry defaults from cdimage converter constructor.
    p.add_argument(
        "--tr0",
        type=float,
        default=22951.52052,
        help="Initial bytes-per-turn proxy (used by non constant-tr modes)",
    )
    p.add_argument(
        "--dtr",
        type=float,
        default=1.3865961805,
        help="Bytes-per-turn increment per revolution (used by non constant-tr modes)",
    )
    p.add_argument("--r0", type=float, default=24.5, help="Inner start radius (mm)")
    p.add_argument("--outer-radius", type=float, default=57.5, help="Outer visible radius (mm)")
    return p


def main() -> None:
    args = build_argparser().parse_args()
    if args.threshold < 0 or args.threshold > 255:
        raise SystemExit("--threshold must be 0..255")
    if args.pattern == "image" and args.image is None:
        raise SystemExit("image path is required when --pattern image")
    if args.pattern == "calibration" and args.image is not None and not args.image.exists():
        # Keep argument order flexible but fail fast on likely mistakes.
        raise SystemExit(f"unexpected image path does not exist: {args.image}")

    efm_table = parse_efm_table(args.efm)
    auto_white, auto_black = choose_black_white_bytes(efm_table, cdr=args.cdr)
    white = args.white_byte if args.white_byte is not None else auto_white
    black = args.black_byte if args.black_byte is not None else auto_black

    if args.pattern == "image":
        img = load_bw_image(args.image, threshold=args.threshold, invert=args.invert)
        sampler = make_image_sampler(
            img=img,
            cd_outer_radius_mm=args.outer_radius,
            white_byte=white,
            black_byte=black,
        )
    else:
        if args.pattern == "calibration":
            sampler = make_calibration_sampler(
                r0=args.r0,
                cd_outer_radius_mm=args.outer_radius,
                white_byte=white,
                black_byte=black,
                invert=args.invert,
                radial_bands=args.radial_bands,
                angular_sectors=args.angular_sectors,
            )
        elif args.pattern == "radial-line-sweep":
            sampler = make_radial_line_sampler(
                white_byte=white,
                black_byte=black,
                invert=args.invert,
                line_angle_deg=args.line_angle_deg,
                line_width_mm=args.line_width_mm,
            )
        else:
            if args.pattern == "spoke-tr0-sweep":
                sampler = make_spokes_sampler(
                    white_byte=white,
                    black_byte=black,
                    invert=args.invert,
                    spokes=args.spokes,
                    spoke_angle_deg=args.spoke_angle_deg,
                    spoke_width_mm=args.spoke_width_mm,
                )
            elif args.pattern == "fiducial-12":
                ring_parts = tuple(float(x.strip()) for x in args.fiducial_rings.split(",") if x.strip() != "")
                angle_parts = tuple(float(x.strip()) for x in args.fiducial_angles.split(",") if x.strip() != "")
                if len(ring_parts) != 3:
                    raise SystemExit("--fiducial-rings must have exactly 3 comma-separated values")
                if len(angle_parts) != 4:
                    raise SystemExit("--fiducial-angles must have exactly 4 comma-separated values")
                sampler = make_fiducial_12_sampler(
                    r0=args.r0,
                    outer_radius_mm=args.outer_radius,
                    white_byte=white,
                    black_byte=black,
                    invert=args.invert,
                    dot_diameter_mm=args.fiducial_dot_mm,
                    ring_fracs=ring_parts,
                    spoke_angles_deg=angle_parts,
                )
            elif args.pattern == "radial-line-rings":
                ring_fracs = tuple(float(x.strip()) for x in args.line_rings_fracs.split(",") if x.strip() != "")
                if len(ring_fracs) != 5:
                    raise SystemExit("--line-rings-fracs must have exactly 5 comma-separated values")
                sampler = make_line_rings_sampler(
                    r0=args.r0,
                    outer_radius_mm=args.outer_radius,
                    white_byte=white,
                    black_byte=black,
                    invert=args.invert,
                    line_angle_deg=args.line_angle_deg,
                    line_width_mm=args.line_width_mm,
                    ring_fracs=ring_fracs,
                    ring_width_mm=args.line_rings_width_mm,
                )
            elif args.pattern == "constant-tr":
                sampler = make_spokes_sampler(
                    white_byte=white,
                    black_byte=black,
                    invert=args.invert,
                    spokes=args.spokes,
                    spoke_angle_deg=args.spoke_angle_deg,
                    spoke_width_mm=args.spoke_width_mm,
                )
            elif args.pattern == "constant-data":
                sampler = make_calibration_sampler(
                    r0=args.r0,
                    cd_outer_radius_mm=args.outer_radius,
                    white_byte=white,
                    black_byte=black,
                    invert=args.invert,
                    radial_bands=2,
                    angular_sectors=2,
                )
            else:
                sampler = make_discrete_tr0_regions_line_sampler(
                    r0=args.r0,
                    outer_radius_mm=args.outer_radius,
                    tr0_base=args.tr0,
                    dtr=args.dtr,
                    white_byte=white,
                    black_byte=black,
                    invert=args.invert,
                    line_angle_deg=args.line_angle_deg,
                    line_width_mm=args.line_width_mm,
                    regions=args.tr0_discrete_regions,
                    tr0_scale_start=args.tr0_discrete_start,
                    tr0_scale_end=args.tr0_discrete_end,
                )
    total_seconds = int(round(args.minutes * 60.0))
    total_bytes = total_seconds * 44100 * 4
    run_tr0 = args.tr0
    run_dtr = args.dtr
    const_trg_info = None
    if args.pattern == "constant-tr":
        trg, tr0_guess, tr_max_guess = derive_constant_trg(
            tr0_guess_dtr=args.dtr_guess,
            r0=args.r0,
            rmax=args.outer_radius,
            total_bytes=total_bytes,
        )
        run_tr0 = trg
        run_dtr = 0.0
        const_trg_info = (trg, tr0_guess, tr_max_guess)
    data_centers_mb: Tuple[float, ...] = tuple()
    if args.pattern == "constant-data":
        data_centers_mb = tuple(float(x.strip()) for x in args.data_centers_mb.split(",") if x.strip() != "")
        if len(data_centers_mb) == 0:
            raise SystemExit("--data-centers-mb must have at least one value")

    print(f"EFM auto-select: white=0x{auto_white:02X} black=0x{auto_black:02X}")
    print(f"Using bytes: white=0x{white:02X} black=0x{black:02X}")
    print(f"Pattern mode: {args.pattern}")
    print(f"Geometry: tr0={run_tr0}, dtr={run_dtr}, r0={args.r0}, outer_radius={args.outer_radius}")
    if args.pattern == "radial-line-sweep":
        print(
            "Radial sweep: "
            f"line_angle_deg={args.line_angle_deg}, "
            f"line_width_mm={args.line_width_mm}, "
            f"dtr_scale={args.dtr_sweep_start}->{args.dtr_sweep_end}, "
            f"shape={args.dtr_sweep_shape}"
        )
    if args.pattern == "spoke-tr0-sweep":
        print(
            "Spoke tr0 sweep: "
            f"spokes={args.spokes}, "
            f"spoke_angle_deg={args.spoke_angle_deg}, "
            f"spoke_width_mm={args.spoke_width_mm}, "
            f"tr0_scale={args.tr0_sweep_start}->{args.tr0_sweep_end}, "
            f"shape={args.tr0_sweep_shape}"
        )
    if args.pattern == "fiducial-12":
        print(
            "Fiducial-12: "
            f"dot_mm={args.fiducial_dot_mm}, "
            f"rings={args.fiducial_rings}, "
            f"angles={args.fiducial_angles}"
        )
    if args.pattern == "radial-line-rings":
        print(
            "Radial line+rings: "
            f"line_angle_deg={args.line_angle_deg}, "
            f"line_width_mm={args.line_width_mm}, "
            f"ring_fracs={args.line_rings_fracs}, "
            f"ring_width_mm={args.line_rings_width_mm}"
        )
    if args.pattern == "radial-line-tr0-discrete":
        print(
            "Radial line discrete tr0: "
            f"line_angle_deg={args.line_angle_deg}, "
            f"line_width_mm={args.line_width_mm}, "
            f"regions={args.tr0_discrete_regions}, "
            f"tr0_scale={args.tr0_discrete_start}->{args.tr0_discrete_end}"
        )
    if args.pattern == "constant-tr" and const_trg_info is not None:
        trg, tr0_guess, tr_max_guess = const_trg_info
        print(
            "Constant-tr spokes: "
            f"spokes={args.spokes}, "
            f"spoke_angle_deg={args.spoke_angle_deg}, "
            f"spoke_width_mm={args.spoke_width_mm}"
        )
        print(
            "Constant-tr bootstrap: "
            f"dtr_guess={args.dtr_guess}, "
            f"tr0_guess={tr0_guess:.6f}, tr_max_guess={tr_max_guess:.6f}, trg={trg:.6f}"
        )
        print("Constant-tr note: --tr0 and --dtr are ignored for generation in this mode.")
    if args.pattern == "constant-data":
        print(
            "Constant-data rings: "
            f"centers_mb={args.data_centers_mb}, "
            f"band_half_width_mb={args.data_band_half_width_mb}, "
            f"center_gap_mb={args.data_center_gap_mb}, "
            f"mb_bytes={DECIMAL_MB}"
        )
        for c in data_centers_mb:
            print(
                f"  center={c:.3f}MB white=[{c-args.data_band_half_width_mb:.3f},{c-0.5*args.data_center_gap_mb:.3f}]"
                f" and [{c+0.5*args.data_center_gap_mb:.3f},{c+args.data_band_half_width_mb:.3f}] MB"
            )
    print(f"Generating {total_seconds}s -> {total_bytes} bytes")

    if args.pattern == "constant-data":
        white_count, black_count = write_cdda_from_byte_iter(
            output_path=args.output,
            byte_iter=generate_constant_data_pattern_bytes(
                n_bytes=total_bytes,
                white_byte=white,
                black_byte=black,
                centers_mb=data_centers_mb,
                band_half_width_mb=args.data_band_half_width_mb,
                center_gap_mb=args.data_center_gap_mb,
            ),
            target_bytes=total_bytes,
            white_byte=white,
            black_byte=black,
        )
    else:
        white_count, black_count = generate_cdda(
            output_path=args.output,
            n_seconds=total_seconds,
            white_byte=white,
            black_byte=black,
            sampler=sampler,
            tr0=run_tr0,
            dtr=run_dtr,
            r0=args.r0,
            outer_radius_mm=args.outer_radius,
            dtr_sweep_start=args.dtr_sweep_start,
            dtr_sweep_end=args.dtr_sweep_end,
            dtr_sweep_shape=args.dtr_sweep_shape,
            tr0_sweep_start=args.tr0_sweep_start,
            tr0_sweep_end=args.tr0_sweep_end,
            tr0_sweep_shape=args.tr0_sweep_shape,
        )
    total = white_count + black_count
    if total > 0:
        white_pct = 100.0 * white_count / total
        black_pct = 100.0 * black_count / total
        print(f"Sampled image bytes: white={white_count} ({white_pct:.3f}%), black={black_count} ({black_pct:.3f}%)")
        if args.pattern == "image" and (white_pct < 5.0 or black_pct < 5.0):
            print("WARNING: One class dominates (>95%). Result may look uniform on disc.")


if __name__ == "__main__":
    main()
