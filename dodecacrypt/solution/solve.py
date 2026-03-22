#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple, cast
import urllib.error
import urllib.request

from PIL import Image


# Sample points as percentages inside a single grid cell.
SAMPLE_POINTS = {
    "center": (0.50, 0.50),
    "top": (0.55, 0.10),
    "top_left": (0.15, 0.35),
    "top_right": (0.85, 0.35),
    "bottom_left": (0.20, 0.75),
    "bottom_right": (0.80, 0.75),
}

FACE_ORDER = ["center", "top", "top_left", "top_right", "bottom_left", "bottom_right"]


@dataclass(frozen=True)
class DodecaSample:
    colors: Dict[str, Tuple[int, int, int, int]]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Sample dodecahedron face colors from grid images and solve "
            "orientation interpretations using the local encryption service."
        )
    )
    parser.add_argument(
        "image",
        nargs="?",
        default="dodeca_flag.png",
        help="Path to RGBA ciphertext image (default: dodeca_flag.png)",
    )
    parser.add_argument(
        "--grid",
        type=int,
        default=6,
        help="Number of cells along each image edge (default: 6)",
    )
    parser.add_argument(
        "--merge-distance",
        type=float,
        default=18.0,
        help="RGB Euclidean distance threshold for merging noisy colors (default: 18)",
    )
    parser.add_argument(
        "--empty-alpha-threshold",
        type=int,
        default=16,
        help=(
            "Treat cells as empty when all sampled alphas are <= this value "
            "(default: 16)."
        ),
    )
    parser.add_argument(
        "--service-endpoint",
        default="http://127.0.0.1:5000/api/encrypt",
        help="Encryption API endpoint (default: http://127.0.0.1:5000/api/encrypt)",
    )
    parser.add_argument(
        "--service-key",
        default="ABCDEFGHIJKL",
        help='12-char key for orientation enumeration (default: "ABCDEFGHIJKL")',
    )
    parser.add_argument(
        "--service-timeout",
        type=float,
        default=10.0,
        help="HTTP timeout for service calls in seconds (default: 10)",
    )
    parser.add_argument(
        "--known-image",
        default="known_example.png",
        help="Path to known calibration image (default: known_example.png)",
    )
    parser.add_argument(
        "--known-grid",
        type=int,
        default=4,
        help="Grid size for known calibration image (default: 4)",
    )
    parser.add_argument(
        "--known-message",
        default="THISISALONGEXAMPLE",
        help='Known plaintext for known calibration image (default: "THISISALONGEXAMPLE")',
    )
    return parser.parse_args()


def rgb_distance(c1: Sequence[int], c2: Sequence[int]) -> float:
    return math.sqrt(sum((int(a) - int(b)) ** 2 for a, b in zip(c1[:3], c2[:3])))


def canonicalize_colors(
    colors: Iterable[Tuple[int, int, int, int]],
    threshold: float,
) -> Tuple[Dict[Tuple[int, int, int, int], int], List[Tuple[int, int, int, int]]]:
    """
    Merge near-identical sampled colors into canonical color IDs.

    Returns:
        color_to_id: mapping original RGBA -> canonical color ID
        canonicals: list of canonical RGBA colors by ID order
    """
    color_to_id: Dict[Tuple[int, int, int, int], int] = {}
    canonicals: List[Tuple[int, int, int, int]] = []

    for color in colors:
        if color in color_to_id:
            continue

        best_id = None
        best_dist = float("inf")
        for i, canonical in enumerate(canonicals):
            d = rgb_distance(color, canonical)
            if d < best_dist:
                best_dist = d
                best_id = i

        if best_id is not None and best_dist <= threshold:
            color_to_id[color] = best_id
        else:
            color_to_id[color] = len(canonicals)
            canonicals.append(color)

    return color_to_id, canonicals


def sample_dodecas(
    image_path: str,
    grid_size: int,
    empty_alpha_threshold: int,
) -> List[DodecaSample]:
    image = Image.open(image_path).convert("RGBA")
    width, height = image.size

    if grid_size <= 0:
        raise ValueError("grid size must be > 0")

    cell_w = width / grid_size
    cell_h = height / grid_size

    samples: List[DodecaSample] = []
    for gy in range(grid_size):
        for gx in range(grid_size):
            x0 = gx * cell_w
            y0 = gy * cell_h

            cell_colors: Dict[str, Tuple[int, int, int, int]] = {}

            for face in FACE_ORDER:
                px_pct, py_pct = SAMPLE_POINTS[face]
                px = int(round(x0 + px_pct * cell_w))
                py = int(round(y0 + py_pct * cell_h))

                # Clamp in case rounded sample lands exactly on the image boundary.
                px = min(max(px, 0), width - 1)
                py = min(max(py, 0), height - 1)

                rgba = image.getpixel((px, py))
                cell_colors[face] = rgba

            alphas = [cell_colors[face][3] for face in FACE_ORDER]
            if max(alphas) <= empty_alpha_threshold:
                continue

            samples.append(
                DodecaSample(
                    colors=cell_colors,
                )
            )

    return samples


def observation_color_ids(
    samples: List[DodecaSample],
    color_to_id: Dict[Tuple[int, int, int, int], int],
) -> List[Tuple[int, int, int, int, int, int]]:
    obs: List[Tuple[int, int, int, int, int, int]] = []
    for sample in samples:
        obs.append(tuple(color_to_id[sample.colors[k]] for k in FACE_ORDER))
    return obs


def rgba_to_hex(rgb_or_rgba: Sequence[int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(
        int(rgb_or_rgba[0]), int(rgb_or_rgba[1]), int(rgb_or_rgba[2])
    )


def encode_base27_message(n: int) -> str:
    if n <= 0:
        raise ValueError("base-27 message index must be positive")
    alphabet = " ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    out: List[str] = []
    while n > 0:
        n, rem = divmod(n, 27)
        out.append(alphabet[rem])
    return "".join(reversed(out))


def call_encrypt_api(
    endpoint: str,
    key: str,
    message: str,
    timeout: float,
) -> dict:
    payload = {"key": key, "message": message}
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Failed API request for message {message!r}: {exc}") from exc


def fetch_service_orientations(
    endpoint: str,
    key: str,
    timeout: float,
) -> List[Tuple[str, ...]]:
    by_index: List[Optional[Tuple[str, ...]]] = [None] * 120

    for idx in range(1, 120):
        msg = encode_base27_message(idx)
        data = call_encrypt_api(endpoint, key, msg, timeout)
        count = int(data.get("count", -1))
        dodecas = data.get("dodecahedra", [])
        if count != 1 or len(dodecas) != 1:
            raise RuntimeError(
                f"Expected one dodecahedron for index {idx} ({msg!r}), got count={count}"
            )
        colors = tuple(str(c).lower() for c in dodecas[0])
        if len(colors) != 12:
            raise RuntimeError(f"Expected 12 colors for index {idx}, got {len(colors)}")
        by_index[idx] = colors

    data0 = call_encrypt_api(endpoint, key, "DL", timeout)
    count0 = int(data0.get("count", -1))
    dodecas0 = data0.get("dodecahedra", [])
    if count0 < 2 or len(dodecas0) < 2:
        raise RuntimeError("Expected message 'DL' to return at least two dodecahedra")
    zero = tuple(str(c).lower() for c in dodecas0[1])
    if len(zero) != 12:
        raise RuntimeError(f"Expected 12 colors for index 0, got {len(zero)}")
    by_index[0] = zero

    missing = [i for i, row in enumerate(by_index) if row is None]
    if missing:
        raise RuntimeError(f"Missing service orientations for indices: {missing}")

    service_orients = [row for row in by_index if row is not None]
    if len(set(service_orients)) != 120:
        raise RuntimeError("Service orientations are not all unique")
    return service_orients


def compose_perm(a: Sequence[int], b: Sequence[int]) -> Tuple[int, ...]:
    # position->source convention: apply b first, then a.
    return tuple(a[b[i]] for i in range(len(a)))


def build_service_group_permutations(
    service_orients: List[Tuple[str, ...]],
) -> List[Tuple[int, ...]]:
    base = service_orients[0]
    if len(set(base)) != 12:
        raise RuntimeError("Service orientation 0 does not contain 12 unique colors")
    index = {color: i for i, color in enumerate(base)}

    out: List[Tuple[int, ...]] = []
    for idx, row in enumerate(service_orients):
        if len(row) != 12:
            raise RuntimeError(f"Service orientation {idx} has {len(row)} colors, expected 12")
        try:
            perm = tuple(index[c] for c in row)
        except KeyError as exc:
            raise RuntimeError(
                f"Service orientation {idx} contains unknown color {exc.args[0]!r}"
            ) from exc
        out.append(perm)

    if len(set(out)) != 120:
        raise RuntimeError("Service permutations are not all unique")
    return out


def derive_known_color_to_service_map_exact(
    known_canonicals: List[Tuple[int, int, int, int]],
    service_orients: List[Tuple[str, ...]],
) -> Dict[int, str]:
    service_palette = [c.lower() for c in service_orients[0]]
    known_to_service: Dict[int, str] = {}
    for kc_id, rgba in enumerate(known_canonicals):
        h = rgba_to_hex(rgba).lower()
        if h not in service_palette:
            raise RuntimeError(
                f"Known-image color {h} is not in service palette; exact mapping expected"
            )
        known_to_service[kc_id] = h

    if len(set(known_to_service.values())) != len(known_canonicals):
        raise RuntimeError("Known-image colors are not a one-to-one match to service palette")

    return known_to_service


def infer_opposite_face_pairs(
    service_group: List[Tuple[int, ...]],
    slot_to_face: Tuple[int, int, int, int, int, int],
) -> List[Tuple[int, int]]:
    visible_positions = list(slot_to_face)

    co_visible = [[0] * 12 for _ in range(12)]
    for p in service_group:
        vis = [p[pos] for pos in visible_positions]
        for i in vis:
            for j in vis:
                co_visible[i][j] += 1

    pairs: List[Tuple[int, int]] = []
    used = set()
    for i in range(12):
        if i in used:
            continue
        candidates = [j for j in range(12) if j != i and co_visible[i][j] == 0]
        if len(candidates) != 1:
            raise RuntimeError("Could not infer unique opposite-face pairing from visibility")
        j = candidates[0]
        if j in used:
            raise RuntimeError("Inconsistent opposite-face inference")
        used.add(i)
        used.add(j)
        pairs.append((min(i, j), max(i, j)))

    pairs = sorted(set(pairs))
    if len(pairs) != 6:
        raise RuntimeError("Expected 6 opposite pairs")
    return pairs


def derive_slot_to_face_from_known(
    known_observations: List[Tuple[int, ...]],
    known_expected: List[int],
    known_color_to_service: Dict[int, str],
    service_orients: List[Tuple[str, ...]],
) -> Tuple[int, int, int, int, int, int]:
    if len(known_observations) != len(known_expected):
        raise RuntimeError("Known observations and expected digits length mismatch")

    slot_faces: List[int] = []
    for s in range(6):
        faces = set()
        for obs, orient_idx in zip(known_observations, known_expected):
            row = service_orients[orient_idx]
            service_color = known_color_to_service[obs[s]]
            faces.add(row.index(service_color))
        if len(faces) != 1:
            raise RuntimeError("Known-example slot->face mapping is ambiguous")
        slot_faces.append(next(iter(faces)))

    slot_to_face = cast(Tuple[int, int, int, int, int, int], tuple(slot_faces))

    for obs, orient_idx in zip(known_observations, known_expected):
        row = service_orients[orient_idx]
        for s in range(6):
            if row[slot_to_face[s]] != known_color_to_service[obs[s]]:
                raise RuntimeError("Known-example consistency check failed for slot->face mapping")

    return slot_to_face


def solve_relative_orientations(
    observed_color_ids: List[Tuple[int, ...]],
    slot_to_face: Tuple[int, int, int, int, int, int],
    service_group: List[Tuple[int, ...]],
) -> List[int]:
    if not observed_color_ids:
        raise RuntimeError("No observed dodecahedra to interpret")

    visible_faces = [tuple(p[s] for s in slot_to_face) for p in service_group]
    num_obs = len(observed_color_ids)
    num_colors = 12

    color_to_face: Dict[int, int] = {}
    face_to_color: Dict[int, int] = {}
    orientations: List[Optional[int]] = [None] * num_obs
    orientations[0] = 0

    # Gauge fix: first dodecahedron is orientation 0 for the unique relative class.
    for s in range(6):
        c = observed_color_ids[0][s]
        f = visible_faces[0][s]
        color_to_face[c] = f
        face_to_color[f] = c

    def candidates_for_obs(obs_idx: int) -> List[Tuple[int, Dict[int, int]]]:
        obs = observed_color_ids[obs_idx]
        out: List[Tuple[int, Dict[int, int]]] = []
        for ori_idx in range(120):
            vf = visible_faces[ori_idx]
            ok = True
            pending: Dict[int, int] = {}
            used_faces = set()
            for s in range(6):
                c = obs[s]
                f = vf[s]
                if f in used_faces:
                    ok = False
                    break
                used_faces.add(f)
                mapped_f = color_to_face.get(c)
                if mapped_f is not None:
                    if mapped_f != f:
                        ok = False
                        break
                else:
                    other_c = face_to_color.get(f)
                    if other_c is not None and other_c != c:
                        ok = False
                        break
                    prev_f = pending.get(c)
                    if prev_f is not None and prev_f != f:
                        ok = False
                        break
                    pending[c] = f
            if ok:
                out.append((ori_idx, pending))
        return out

    def search() -> bool:
        if all(v is not None for v in orientations):
            return len(color_to_face) == num_colors

        next_idx = -1
        next_candidates: List[Tuple[int, Dict[int, int]]] = []
        best_len = 10**9
        for i in range(num_obs):
            if orientations[i] is not None:
                continue
            cands = candidates_for_obs(i)
            if not cands:
                return False
            if len(cands) < best_len:
                best_len = len(cands)
                next_idx = i
                next_candidates = cands
                if best_len == 1:
                    break

        for ori_idx, pending in next_candidates:
            orientations[next_idx] = ori_idx
            added: List[Tuple[int, int]] = []
            ok = True
            for c, f in pending.items():
                if c in color_to_face and color_to_face[c] != f:
                    ok = False
                    break
                if f in face_to_color and face_to_color[f] != c:
                    ok = False
                    break
                if c not in color_to_face:
                    color_to_face[c] = f
                    face_to_color[f] = c
                    added.append((c, f))
            if ok and search():
                return True
            for c, f in reversed(added):
                del color_to_face[c]
                del face_to_color[f]
            orientations[next_idx] = None

        return False

    if not search():
        raise RuntimeError("Could not find a consistent relative orientation assignment")

    out = [v for v in orientations if v is not None]
    if len(out) != num_obs:
        raise RuntimeError("Internal error while finalizing orientations")
    return out


def orientation_digits_to_int(digits: Sequence[int], base: int = 120) -> int:
    value = 0
    for d in digits:
        if d < 0 or d >= base:
            raise ValueError(f"Digit {d} out of range for base {base}")
        value = value * base + d
    return value


def int_to_base27_text(value: int) -> str:
    if value < 0:
        raise ValueError("Value must be non-negative")
    alphabet = "_ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    if value == 0:
        return "_"
    chars: List[str] = []
    while value > 0:
        value, rem = divmod(value, 27)
        chars.append(alphabet[rem])
    return "".join(reversed(chars))


def base27_text_to_int(text: str) -> int:
    alphabet = "_ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    index = {ch: i for i, ch in enumerate(alphabet)}
    value = 0
    for ch in text.upper():
        if ch == " ":
            ch = "_"
        if ch not in index:
            raise ValueError(f"Unsupported base-27 character: {ch!r}")
        value = value * 27 + index[ch]
    return value


def int_to_base_digits(value: int, base: int) -> List[int]:
    if value < 0:
        raise ValueError("Value must be non-negative")
    if base <= 1:
        raise ValueError("Base must be >= 2")
    if value == 0:
        return [0]
    out: List[int] = []
    while value > 0:
        value, rem = divmod(value, base)
        out.append(rem)
    out.reverse()
    return out


def rows_from_relative_baseline(
    baseline: List[int],
    service_group: List[Tuple[int, ...]],
) -> List[List[int]]:
    perm_to_idx = {p: i for i, p in enumerate(service_group)}
    rows: List[List[int]] = []
    for guess in range(120):
        pg = service_group[guess]
        row = [perm_to_idx[compose_perm(pg, service_group[idx])] for idx in baseline]
        rows.append(row)
    return rows


def main() -> None:
    args = parse_args()
    samples = sample_dodecas(args.image, args.grid, args.empty_alpha_threshold)
    known_samples = sample_dodecas(args.known_image, args.known_grid, args.empty_alpha_threshold)

    all_colors = [sample.colors[face] for sample in samples for face in FACE_ORDER]
    color_to_id, canonicals = canonicalize_colors(all_colors, threshold=args.merge_distance)
    known_all_colors = [sample.colors[face] for sample in known_samples for face in FACE_ORDER]
    known_color_to_id, known_canonicals = canonicalize_colors(
        known_all_colors, threshold=args.merge_distance
    )

    print(f"Detected dodecahedra: {len(samples)}")
    print(f"Canonical colors after merge: {len(canonicals)}")
    print()

    for color_id, rgba in enumerate(canonicals):
        print(f"COLOR {color_id:02d}: rgba={rgba}")

    if len(canonicals) != 12:
        raise ValueError(f"Expected 12 canonical colors, got {len(canonicals)}")
    if len(known_canonicals) != 12:
        raise ValueError(f"Expected 12 canonical colors in known image, got {len(known_canonicals)}")

    observations = observation_color_ids(samples, color_to_id)
    known_observations_local = observation_color_ids(known_samples, known_color_to_id)

    if len(args.service_key) != 12:
        raise ValueError("service key must be 12 characters")

    print()
    print(f"Querying service endpoint: {args.service_endpoint}")
    service_orients = fetch_service_orientations(
        args.service_endpoint,
        args.service_key,
        args.service_timeout,
    )
    service_group = build_service_group_permutations(service_orients)
    known_value = base27_text_to_int(args.known_message)
    known_expected = int_to_base_digits(known_value, 120)
    if len(known_expected) != len(known_observations_local):
        raise RuntimeError(
            f"Known message produces {len(known_expected)} base-120 digits, "
            f"but known image has {len(known_observations_local)} dodecahedra"
        )
    known_color_to_service = derive_known_color_to_service_map_exact(known_canonicals, service_orients)
    slot_to_face = derive_slot_to_face_from_known(
        known_observations_local,
        known_expected,
        known_color_to_service,
        service_orients,
    )
    opposite_pairs = infer_opposite_face_pairs(service_group, slot_to_face)

    print()
    print("Known example color scheme (service palette):")
    for kc_id, rgba in enumerate(known_canonicals):
        print(f"K{kc_id:02d} {rgba_to_hex(rgba)} -> {known_color_to_service[kc_id]}")
    print()
    print("Known message base120 orientations:")
    print(", ".join(str(v) for v in known_expected))
    print()
    print("Service list-position mapping for sampled slots:")
    for slot_idx, slot_name in enumerate(FACE_ORDER):
        print(f"{slot_name:12s} -> service_position[{slot_to_face[slot_idx]}]")
    print()
    print("Opposite face pairs (service list positions):")
    for a, b in opposite_pairs:
        print(f"{a:02d} <-> {b:02d}")

    baseline = solve_relative_orientations(
        observations,
        slot_to_face,
        service_group,
    )
    if baseline[0] != 0:
        raise RuntimeError("Relative baseline is not gauge-fixed to 0 at index 0")
    interpretation_rows = rows_from_relative_baseline(baseline, service_group)

    if len(interpretation_rows) != 120:
        raise RuntimeError(f"Expected 120 orientation interpretations, got {len(interpretation_rows)}")

    print()
    print("Relative orientation baseline (first dodecahedron fixed to 0):")
    print(", ".join(str(v) for v in baseline))
    print()
    print("Orientation interpretations for 26 dodecahedra (119 lines; guesses 1..119):")
    for row in interpretation_rows[1:]:
        msg_num = orientation_digits_to_int(row, base=120)
        msg_txt = int_to_base27_text(msg_num)
        print(", ".join(str(v) for v in row))
        print(msg_txt)
        print()


if __name__ == "__main__":
    main()
