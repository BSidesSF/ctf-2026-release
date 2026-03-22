import itertools
import math
from dataclasses import dataclass
from typing import List, Sequence, Tuple

from flask import Flask, jsonify, render_template, request, send_from_directory

PHI = (1 + math.sqrt(5)) / 2
INV_PHI = 1 / PHI
DEBUG = False
MAX_DODECAHEDRA = 256
MAX_MESSAGE_LENGTH = math.floor(math.log(119**256, 27))

VERTICES: List[Tuple[float, float, float]] = [
    (-1, -1, -1),
    (-1, -1, 1),
    (-1, 1, -1),
    (-1, 1, 1),
    (1, -1, -1),
    (1, -1, 1),
    (1, 1, -1),
    (1, 1, 1),
    (0, -INV_PHI, -PHI),
    (0, -INV_PHI, PHI),
    (0, INV_PHI, -PHI),
    (0, INV_PHI, PHI),
    (-INV_PHI, -PHI, 0),
    (-INV_PHI, PHI, 0),
    (INV_PHI, -PHI, 0),
    (INV_PHI, PHI, 0),
    (-PHI, 0, -INV_PHI),
    (PHI, 0, -INV_PHI),
    (-PHI, 0, INV_PHI),
    (PHI, 0, INV_PHI),
]

ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
ALPHABET_COLORS = {
    "A": "#e6194b",
    "B": "#3cb44b",
    "C": "#ffe119",
    "D": "#4363d8",
    "E": "#f58231",
    "F": "#911eb4",
    "G": "#46f0f0",
    "H": "#f032e6",
    "I": "#bcf60c",
    "J": "#fabebe",
    "K": "#008080",
    "L": "#e6beff",
    "M": "#9a6324",
    "N": "#fffac8",
    "O": "#800000",
    "P": "#aaffc3",
    "Q": "#808000",
    "R": "#ffd8b1",
    "S": "#000075",
    "T": "#808080",
    "U": "#ff7f00",
    "V": "#00a6ff",
    "W": "#d81b60",
    "X": "#4caf50",
    "Y": "#aa00ff",
    "Z": "#00c853",
}


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def mag(v):
    return math.sqrt(dot(v, v))


def scale(v, s):
    return (v[0] * s, v[1] * s, v[2] * s)


def normalize(v):
    m = mag(v)
    if m < 1e-12:
        return (0.0, 0.0, 0.0)
    return scale(v, 1.0 / m)


def centroid(points):
    n = len(points)
    return (
        sum(p[0] for p in points) / n,
        sum(p[1] for p in points) / n,
        sum(p[2] for p in points) / n,
    )


def edge_key(a, b):
    return (a, b) if a < b else (b, a)


def deg(value):
    return (value * math.pi) / 180.0


def dist(a, b):
    return math.dist(a, b)


def planar(ids, verts):
    p0, p1, p2 = [verts[i] for i in ids[:3]]
    n = cross(sub(p1, p0), sub(p2, p0))
    nn = mag(n)
    if nn < 1e-8:
        return False
    unit = scale(n, 1 / nn)
    for idx in ids[3:]:
        d = dot(sub(verts[idx], p0), unit)
        if abs(d) > 1e-6:
            return False
    return True


def hull_face(ids, verts):
    p0, p1, p2 = [verts[i] for i in ids[:3]]
    n = cross(sub(p1, p0), sub(p2, p0))
    nn = mag(n)
    if nn < 1e-8:
        return False
    n = scale(n, 1 / nn)
    pos = 0
    neg = 0
    face_set = set(ids)
    for i, p in enumerate(verts):
        if i in face_set:
            continue
        d = dot(sub(p, p0), n)
        if d > 1e-6:
            pos += 1
        if d < -1e-6:
            neg += 1
        if pos > 0 and neg > 0:
            return False
    return True


def degree_in_set(v, ids, e_set):
    d = 0
    for u in ids:
        if u != v and edge_key(v, u) in e_set:
            d += 1
    return d


def is_connected(ids, e_set):
    node_set = set(ids)
    stack = [ids[0]]
    seen = set()
    while stack:
        v = stack.pop()
        if v in seen:
            continue
        seen.add(v)
        for u in node_set:
            if u != v and edge_key(u, v) in e_set and u not in seen:
                stack.append(u)
    return len(seen) == len(ids)


def order_face(ids, verts):
    points = [verts[i] for i in ids]
    c = centroid(points)
    n = normalize(cross(sub(points[1], points[0]), sub(points[2], points[0])))
    axis_u = normalize(sub(points[0], c))
    axis_v = normalize(cross(n, axis_u))
    ordered = []
    for idx in ids:
        v = sub(verts[idx], c)
        x = dot(v, axis_u)
        y = dot(v, axis_v)
        ordered.append((math.atan2(y, x), idx))
    ordered.sort()
    return [x[1] for x in ordered]


def compute_edges(verts):
    out = []
    e_set = set()
    for i in range(len(verts)):
        for j in range(i + 1, len(verts)):
            if dist(verts[i], verts[j]) < 1.24:
                out.append((i, j))
                e_set.add((i, j))
    return out, e_set


def compute_faces(verts, e_set):
    face_sets = []
    n = len(verts)
    for a in range(n - 4):
        for b in range(a + 1, n - 3):
            for c in range(b + 1, n - 2):
                for d in range(c + 1, n - 1):
                    for e in range(d + 1, n):
                        ids = [a, b, c, d, e]
                        if not planar(ids, verts):
                            continue
                        degs = [degree_in_set(i, ids, e_set) for i in ids]
                        if any(x != 2 for x in degs) or not is_connected(ids, e_set):
                            continue
                        if not hull_face(ids, verts):
                            continue
                        face_sets.append(order_face(ids, verts))
    return face_sets


def rotate_vertices(verts, ax, ay, az):
    sx, cx = math.sin(ax), math.cos(ax)
    sy, cy = math.sin(ay), math.cos(ay)
    sz, cz = math.sin(az), math.cos(az)
    out = []
    for x0, y0, z0 in verts:
        x1 = x0
        y1 = y0 * cx - z0 * sx
        z1 = y0 * sx + z0 * cx
        x2 = x1 * cy + z1 * sy
        y2 = y1
        z2 = -x1 * sy + z1 * cy
        x3 = x2 * cz - y2 * sz
        y3 = x2 * sz + y2 * cz
        z3 = z2
        out.append((x3, y3, z3))
    return out


def project_ortho(verts):
    return [(x, -y) for x, y, _ in verts]


def axis_angle_matrix(axis, angle):
    x, y, z = normalize(axis)
    c = math.cos(angle)
    s = math.sin(angle)
    t = 1 - c
    return (
        (t * x * x + c, t * x * y - s * z, t * x * z + s * y),
        (t * x * y + s * z, t * y * y + c, t * y * z - s * x),
        (t * x * z - s * y, t * y * z + s * x, t * z * z + c),
    )


def identity_matrix3():
    return ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def mat_mul3(a, b):
    out = [[0.0, 0.0, 0.0] for _ in range(3)]
    for r in range(3):
        for c in range(3):
            out[r][c] = a[r][0] * b[0][c] + a[r][1] * b[1][c] + a[r][2] * b[2][c]
    return tuple(tuple(row) for row in out)


def mat_vec3(m, v):
    return (
        m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2],
        m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2],
        m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2],
    )


def matrix_key(m):
    return ",".join(f"{x:.6f}" for row in m for x in row)


def enumerate_matrix_group(generators, max_count):
    out = []
    seen = set()
    queue = [identity_matrix3()]
    while queue and len(out) < max_count:
        m = queue.pop(0)
        k = matrix_key(m)
        if k in seen:
            continue
        seen.add(k)
        out.append(m)
        for g in generators:
            queue.append(mat_mul3(g, m))
    return out


def permutation_from_matrix(matrix, face_centers):
    out = []
    for c in face_centers:
        rc = mat_vec3(matrix, c)
        best_j = 0
        best_dot = -1e30
        for j, fc in enumerate(face_centers):
            s = dot(rc, fc)
            if s > best_dot:
                best_dot = s
                best_j = j
        out.append(best_j)
    return out


def build_face_neighbors(face_ids):
    neighbors = [[] for _ in range(len(face_ids))]
    for i in range(len(face_ids)):
        a = set(face_ids[i])
        for j in range(i + 1, len(face_ids)):
            shared = sum(1 for v in face_ids[j] if v in a)
            if shared == 2:
                neighbors[i].append(j)
                neighbors[j].append(i)
    return neighbors


def project_to_plane(v, axis):
    k = dot(v, axis)
    return sub(v, scale(axis, k))


def order_ring_neighbors(center_face, ring_faces, centers3):
    axis = normalize(centers3[center_face])
    u = project_to_plane(centers3[ring_faces[0]], axis)
    if mag(u) < 1e-8:
        u = project_to_plane(centers3[ring_faces[1]], axis)
    u = normalize(u)
    v = normalize(cross(axis, u))
    arr = []
    for fid in ring_faces:
        p = normalize(project_to_plane(centers3[fid], axis))
        angle = math.atan2(dot(p, v), dot(p, u))
        arr.append((angle, fid))
    arr.sort()
    return [x[1] for x in arr]


def rotate_array(arr, shift):
    n = len(arr)
    out = [0] * n
    for i, x in enumerate(arr):
        out[(i + shift + n) % n] = x
    return out


def same_array(a, b):
    return len(a) == len(b) and all(x == y for x, y in zip(a, b))


def invert_perm(p):
    inv = [0] * len(p)
    for i, v in enumerate(p):
        inv[v] = i
    return inv


def compose_perm(a, b):
    return [a[b[i]] for i in range(len(b))]


def identity_perm(n):
    return list(range(n))


def is_identity_perm(p):
    return all(i == x for i, x in enumerate(p))


def find_spin_permutation(top_slot, top_ring, perms):
    fixed_top = [p for p in perms if p[top_slot] == top_slot]
    identity = identity_perm(len(perms[0]))
    for p in fixed_top:
        if is_identity_perm(p):
            continue
        mapped = [p[x] for x in top_ring]
        if same_array(mapped, rotate_array(top_ring, 1)):
            return p
        if same_array(mapped, rotate_array(top_ring, -1)):
            return invert_perm(p)
    for p in fixed_top:
        if not is_identity_perm(p):
            return p
    return identity


def pick_canonical_top_candidate(candidates, anchor_slot):
    def key_fn(p):
        inv = invert_perm(p)
        return (inv[anchor_slot], ",".join(str(x) for x in p))

    return sorted(candidates, key=key_fn)[0]


def hungarian(cost):
    n = len(cost)
    u = [0.0] * (n + 1)
    v = [0.0] * (n + 1)
    p = [0] * (n + 1)
    way = [0] * (n + 1)

    for i in range(1, n + 1):
        p[0] = i
        j0 = 0
        minv = [float("inf")] * (n + 1)
        used = [False] * (n + 1)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = float("inf")
            j1 = 0
            for j in range(1, n + 1):
                if used[j]:
                    continue
                cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                if cur < minv[j]:
                    minv[j] = cur
                    way[j] = j0
                if minv[j] < delta:
                    delta = minv[j]
                    j1 = j
            for j in range(n + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break

    assignment = [0] * n
    for j in range(1, n + 1):
        assignment[p[j] - 1] = j - 1
    return assignment


def build_mirror_map(centers2):
    n = len(centers2)
    cost = [[0.0 for _ in range(n)] for _ in range(n)]
    for i, (x, y) in enumerate(centers2):
        for j in range(n):
            dx = -x - centers2[j][0]
            dy = y - centers2[j][1]
            cost[i][j] = dx * dx + dy * dy
    return hungarian(cost)


@dataclass
class OrientationPlan:
    ordered60: List[List[int]]
    mirror_map: List[int]


EDGE_LIST, EDGE_SET = compute_edges(VERTICES)
FACES = compute_faces(VERTICES, EDGE_SET)


def build_symmetry_permutations():
    face_centers = [centroid([VERTICES[i] for i in ids]) for ids in FACES]
    base_generators = [
        axis_angle_matrix(normalize(face_centers[0]), deg(72)),
        axis_angle_matrix(normalize(VERTICES[0]), deg(120)),
    ]
    matrices = enumerate_matrix_group(base_generators, 80)
    if len(matrices) < 60:
        expanded = [
            *[axis_angle_matrix(normalize(c), deg(72)) for c in face_centers[:3]],
            *[axis_angle_matrix(normalize(v), deg(120)) for v in VERTICES[:3]],
        ]
        matrices = enumerate_matrix_group(expanded, 120)

    unique = {}
    for m in matrices:
        p = permutation_from_matrix(m, face_centers)
        unique[tuple(p)] = p
    return list(unique.values())


SYMMETRY_PERMS = build_symmetry_permutations()


def build_orientation_plan():
    view = rotate_vertices(VERTICES, deg(45), deg(0), deg(0))
    projected = project_ortho(view)

    centers3 = [centroid([view[i] for i in ids]) for ids in FACES]
    z_scores = [sum(view[i][2] for i in ids) / len(ids) for ids in FACES]
    sorted_by_z = [x[1] for x in sorted([(z, i) for i, z in enumerate(z_scores)], reverse=True)]

    top_slot = sorted_by_z[0]
    bottom_slot = sorted_by_z[-1]

    neighbors = build_face_neighbors(FACES)
    top_ring = order_ring_neighbors(top_slot, neighbors[top_slot], centers3)
    bottom_ring = order_ring_neighbors(bottom_slot, neighbors[bottom_slot], centers3)
    top_face_order = [top_slot, *top_ring, *bottom_ring, bottom_slot]

    spin = find_spin_permutation(top_slot, top_ring, SYMMETRY_PERMS)
    spin_powers = [identity_perm(len(FACES))]
    for _ in range(1, 5):
        spin_powers.append(compose_perm(spin_powers[-1], spin))

    ordered60 = []
    for top_sticker in top_face_order:
        candidates = [p for p in SYMMETRY_PERMS if p[top_sticker] == top_slot]
        if not candidates:
            continue
        base = pick_canonical_top_candidate(candidates, top_ring[0])
        for k in range(5):
            ordered60.append(compose_perm(spin_powers[k], base))

    unique60 = []
    seen = set()
    for p in ordered60:
        key = tuple(p)
        if key not in seen:
            seen.add(key)
            unique60.append(p)
    if len(unique60) < 60:
        for p in SYMMETRY_PERMS:
            key = tuple(p)
            if key not in seen:
                seen.add(key)
                unique60.append(p)
            if len(unique60) == 60:
                break

    centers2 = []
    for ids in FACES:
        pts = [projected[i] for i in ids]
        centers2.append((sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)))

    mirror_map = build_mirror_map(centers2)
    return OrientationPlan(ordered60=unique60[:60], mirror_map=mirror_map)


ORIENTATION_PLAN = build_orientation_plan()


def normalize_orientation(value):
    return ((value % 120) + 120) % 120


def slot_to_sticker_for_orientation(value):
    n = normalize_orientation(value)
    if not ORIENTATION_PLAN.ordered60:
        return identity_perm(len(FACES))

    base = ORIENTATION_PLAN.ordered60[n % 60]
    slot_to_sticker = invert_perm(base)
    if n < 60:
        return slot_to_sticker

    inv_mirror = invert_perm(ORIENTATION_PLAN.mirror_map)
    return [slot_to_sticker[inv_mirror[slot]] for slot in range(len(slot_to_sticker))]


def sanitize_letters(text: str) -> str:
    return "".join(ch for ch in text.upper() if "A" <= ch <= "Z")


def normalize_base27_message(text: str) -> str:
    text = text.upper().replace(" ", "_")
    normalized = "".join(ch for ch in text if ch == "_" or ("A" <= ch <= "Z"))
    return normalized.lstrip("_")


def base27_message_to_int(msg: str) -> int:
    value = 0
    for ch in msg:
        symbol_value = 0 if ch == "_" else (ord(ch) - ord("A") + 1)
        value = value * 27 + symbol_value
    return value


def int_to_base120_digits(value: int) -> List[int]:
    if value == 0:
        return [0]
    out = []
    n = value
    while n > 0:
        out.append(n % 120)
        n //= 120
    out.reverse()
    return out


def base_colors_from_key(key: str) -> List[str]:
    sanitized = sanitize_key(key)
    return [ALPHABET_COLORS[ch] for ch in sanitized]


def sanitize_key(key: str) -> str:
    letters = sanitize_letters(key)
    if len(letters) >= 12:
        return letters[:12]
    needed = 12 - len(letters)
    return letters + ALPHABET[:needed]


def encode_message(key: str, message: str):
    normalized = normalize_base27_message(message)[:MAX_MESSAGE_LENGTH]
    sanitized_key = sanitize_key(key)
    base_colors = [ALPHABET_COLORS[ch] for ch in sanitized_key]
    base120_orientations = int_to_base120_digits(base27_message_to_int(normalized)) if normalized else []

    dodecahedra = []
    for orientation in base120_orientations:
        slot_to_sticker = slot_to_sticker_for_orientation(orientation)
        face_colors = [base_colors[slot_to_sticker[slot] % 12] for slot in range(12)]
        dodecahedra.append(face_colors)

    response = {
        "sanitized_key": sanitized_key,
        "sanitized_message": normalized,
        "count": len(dodecahedra),
        "dodecahedra": dodecahedra,
    }
    if DEBUG:
        response["dodeca_debug_values"] = base120_orientations
    return response


app = Flask(__name__, template_folder="templates", static_folder="static")


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/favicon.ico")
def favicon():
    return send_from_directory(app.static_folder, "favicon.png", mimetype="image/png")


@app.route("/api/encrypt", methods=["POST"])
def encrypt():
    payload = request.get_json(silent=True) or {}
    key = payload.get("key", "")
    message = payload.get("message", "")
    if not isinstance(key, str):
        key = str(key)
    if not isinstance(message, str):
        message = str(message)
    return jsonify(encode_message(key, message))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=12120)
