import re

from flask import Flask, jsonify, render_template, request, send_from_directory

app = Flask(__name__, static_folder="grid", static_url_path="/grid")
SHOW_DEBUG_BUTTONS = False
INCANTATION_LIMIT = 100
ARCANA_LIMIT = 10
SECRET_MESSAGE = "murmurs from the beyond"
SECRET_KEY = "ectoplasm"
SECRET_DISPLAY_ARCANA = "?????????"
ALPHABET_25 = "ABCDEFGHJKLMNOPQRSTUVWXYZ"
GRID_SIZE = 5
BASE_GRID = [
    ["A", "B", "C", "D", "E"],
    ["F", "G", "H", "J", "K"],
    ["L", "M", "N", "O", "P"],
    ["Q", "R", "S", "T", "U"],
    ["V", "W", "X", "Y", "Z"],
]
LETTER_VALUES = {char: index for index, char in enumerate(ALPHABET_25)}


def normalize_text(value: str, limit: int) -> str:
    truncated = value[:limit]
    normalized = re.sub(r"[^A-Z]", "", truncated.upper())
    return normalized.replace("I", "J")


def normalize_incantation(value: str, limit: int) -> str:
    truncated = value[:limit]
    uppercase = truncated.upper().replace("I", "J")
    return re.sub(r"[^A-Z ]", "", uppercase)


def normalize_arcana(value: str, limit: int) -> str:
    return normalize_text(value, limit)


def encrypt_incantation(incantation: str, arcana: str) -> str:
    grid = [row[:] for row in BASE_GRID]
    column_swap_index = 0
    row_swap_index = 0

    for arcana_index, letter in enumerate(arcana):
        target_index = LETTER_VALUES[letter] % GRID_SIZE

        if arcana_index % 2 == 0:
            if column_swap_index >= GRID_SIZE:
                continue
            for row in range(GRID_SIZE):
                grid[row][column_swap_index], grid[row][target_index] = (
                    grid[row][target_index],
                    grid[row][column_swap_index],
                )
            column_swap_index += 1
        else:
            if row_swap_index >= GRID_SIZE:
                continue
            grid[row_swap_index], grid[target_index] = grid[target_index], grid[row_swap_index]
            row_swap_index += 1

    substitution = {}
    for row in range(GRID_SIZE):
        for column in range(GRID_SIZE):
            substitution[BASE_GRID[row][column]] = grid[row][column]

    encrypted = []
    for letter in incantation:
        if letter == " ":
            encrypted.append(" ")
        else:
            encrypted.append(substitution[letter])
    return "".join(encrypted)


@app.route("/")
def index() -> str:
    return render_template(
        "index.html",
        show_debug_buttons=SHOW_DEBUG_BUTTONS,
        incantation="",
        arcana="",
        playback_sequence=[],
    )


@app.route("/invoke", methods=["POST"])
def invoke():
    normalized_incantation = normalize_incantation(
        request.form.get("incantation", ""), INCANTATION_LIMIT
    )
    arcana = normalize_arcana(request.form.get("arcana", ""), ARCANA_LIMIT)
    encrypted_incantation = encrypt_incantation(normalized_incantation, arcana)
    return jsonify(
        {
            "incantation_text": normalized_incantation,
            "arcana_text": arcana,
            "display_arcana": arcana,
            "playback_sequence": list(encrypted_incantation),
        }
    )


@app.route("/summon-litany", methods=["POST"])
def summon_litany():
    normalized_secret_message = normalize_incantation(SECRET_MESSAGE, INCANTATION_LIMIT)
    normalized_secret_key = normalize_arcana(SECRET_KEY, ARCANA_LIMIT)
    encrypted_secret_message = encrypt_incantation(normalized_secret_message, normalized_secret_key)
    return jsonify(
        {
            "display_arcana": SECRET_DISPLAY_ARCANA,
            "playback_sequence": list(encrypted_secret_message),
        }
    )


@app.route("/ambience/<path:filename>")
def ambience(filename: str):
    return send_from_directory("ambience", filename)


@app.route("/favicon.ico")
def favicon():
    return send_from_directory(".", "favicon.ico")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
