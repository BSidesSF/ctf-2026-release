import base64
import re
from pathlib import Path

from flask import Flask, abort, jsonify, render_template, request, send_from_directory

app = Flask(__name__, template_folder=".")
BASE_DIR = Path(__file__).parent
SAMPLE_DIR = BASE_DIR / "samp"
IMG_DIR = BASE_DIR / "imgs"
ICON_DIR = BASE_DIR / "icons"
FLAG_PATH = BASE_DIR / "secret_flag.png"

# Keep this server-side only.
SECRET_CODE = ["J", "D", "G", "T", "D", "J", "H", "T", "D", "G", "T", "E", "F", "J"] # HP

TUNE = {
    "unit_ms": 200,
    "notes": [
        "B4",
        "E5",
        "G5",
        "F#5",
        "E5",
        "B5",
        "A5",
        "F#5",
        "E5",
        "G5",
        "F#5",
        "D#5",
        "F5",
        "B4",
    ],
    "units": [1, 3, 1, 1.5, 3, 1, 5, 5, 3, 1, 1, 3, 1, 8],
}

# Use a middle octave group for the 12-key keyboard.
KEYBOARD_NOTE_MAP = {
    "A": "C4",
    "W": "C#4",
    "S": "D4",
    "E": "D#4",
    "D": "E4",
    "F": "F4",
    "T": "F#4",
    "G": "G4",
    "Y": "G#4",
    "H": "A4",
    "U": "A#4",
    "J": "B4",
}


def build_note_sample_map() -> dict[str, str]:
    """Map note names (e.g. C4) to sample file names in samp/.

    Prefer webm, but allow wav fallback for local/dev compatibility.
    """
    note_re = re.compile(r"^(?:\d{2}_)?([A-G](?:#|S)?\d)\.(webm|wav)$", re.IGNORECASE)
    note_map: dict[str, str] = {}
    # Extension priority: first match wins.
    for ext in ("webm", "wav"):
        for path in sorted(SAMPLE_DIR.glob(f"*.{ext}")):
            m = note_re.match(path.name)
            if not m:
                continue
            note = m.group(1).upper().replace("S", "#")
            if note not in note_map:
                note_map[note] = path.name
    return note_map


NOTE_SAMPLE_MAP = build_note_sample_map()


def load_flag_base64() -> str:
    if FLAG_PATH.is_file():
        return base64.b64encode(FLAG_PATH.read_bytes()).decode("ascii")
    # Local dev fallback when secret_flag.png lives one directory up.
    fallback = BASE_DIR.parent / "secret_flag.png"
    if fallback.is_file():
        return base64.b64encode(fallback.read_bytes()).decode("ascii")
    raise RuntimeError(f"Missing flag image: checked {FLAG_PATH} and {fallback}")


FLAG_BASE64 = load_flag_base64()


def build_image_urls() -> list[str]:
    """
    Return image URLs in numeric masked order.
    Supports both:
    - masked_<n>.<ext>
    - <n>_masked.<ext>
    """
    masked_re = re.compile(
        r"^(?:masked_(\d+)|(\d+)_masked)\.(avif|png|webp|jpg|jpeg)$",
        re.IGNORECASE,
    )
    matched_by_idx: dict[int, Path] = {}
    fallback: list[Path] = []

    # Prefer AVIF, then other common formats for fallback compatibility.
    for ext in ("avif", "png", "webp", "jpg", "jpeg"):
        for path in IMG_DIR.glob(f"*.{ext}"):
            if not path.is_file():
                continue
            m = masked_re.match(path.name)
            if m:
                idx = int(m.group(1) or m.group(2))
                if idx not in matched_by_idx:
                    matched_by_idx[idx] = path
            else:
                fallback.append(path)

    if matched_by_idx:
        return [f"/imgs/{matched_by_idx[idx].name}" for idx in sorted(matched_by_idx)]

    return [f"/imgs/{p.name}" for p in sorted(fallback)]


@app.get("/")
def index():
    keyboard_samples = {}
    for letter, note in KEYBOARD_NOTE_MAP.items():
        sample_file = NOTE_SAMPLE_MAP.get(note)
        if not sample_file:
            raise RuntimeError(f"Missing sample for note {note}")
        keyboard_samples[letter] = f"/samples/{sample_file}"

    tune_sample_urls = {}
    for note in set(TUNE["notes"]):
        sample_file = NOTE_SAMPLE_MAP.get(note)
        if not sample_file:
            raise RuntimeError(f"Missing tune sample for note {note}")
        tune_sample_urls[note] = f"/samples/{sample_file}"

    image_urls = build_image_urls()

    return render_template(
        "flask_index.html",
        keyboard_samples=keyboard_samples,
        tune_sample_urls=tune_sample_urls,
        image_urls=image_urls,
        zoom_icon_url="/icons/mag.png",
        cat_icon_url="/icons/anim_cat.png",
        compass_icons={
            "cN": "/icons/compass_n.png",
            "cNE": "/icons/compass_ne.png",
            "cE": "/icons/compass_e.png",
            "cSE": "/icons/compass_se.png",
            "cS": "/icons/compass_s.png",
            "cSW": "/icons/compass_sw.png",
            "cW": "/icons/compass_w.png",
            "cNW": "/icons/compass_nw.png",
        },
    )


@app.get("/samples/<path:filename>")
def sample_file(filename: str):
    if "/" in filename or filename.startswith("."):
        abort(404)
    path = SAMPLE_DIR / filename
    if not path.is_file():
        abort(404)
    return send_from_directory(SAMPLE_DIR, filename)


@app.get("/imgs/<path:filename>")
def image_file(filename: str):
    if "/" in filename or filename.startswith("."):
        abort(404)
    path = IMG_DIR / filename
    if not path.is_file():
        abort(404)
    return send_from_directory(IMG_DIR, filename)


@app.get("/icons/<path:filename>")
def icon_file(filename: str):
    if "/" in filename or filename.startswith("."):
        abort(404)
    path = ICON_DIR / filename
    if not path.is_file():
        abort(404)
    return send_from_directory(ICON_DIR, filename)


@app.get("/favicon.ico")
def favicon():
    return send_from_directory(ICON_DIR, "earth_icon.png")


@app.post("/check")
def check_code():
    payload = request.get_json(silent=True) or {}
    sequence = payload.get("sequence", [])

    if not isinstance(sequence, list) or not all(isinstance(k, str) for k in sequence):
        return jsonify({"ok": False, "error": "Invalid sequence payload."}), 400

    normalized = [k.upper().strip() for k in sequence]
    if normalized == SECRET_CODE:
        return jsonify({"ok": True, "tune": TUNE, "flag_png_b64": FLAG_BASE64})

    return jsonify({"ok": False})


if __name__ == "__main__":
    app.run(debug=True)
