import numpy as np
from PIL import Image
import sys

def solve_caesar2(original_path, shifted_path):
    orig_img = Image.open(original_path).convert("RGB")
    shifted_img = Image.open(shifted_path).convert("RGB")

    orig_data = np.array(orig_img, dtype=np.int32)
    shifted_data = np.array(shifted_img, dtype=np.int32)
    h, w, c = orig_data.shape

    print("[*] Comparing images row by row to find shifts...")
    row_shifts = []

    for y in range(h):
        match_found = False
        for shift in range(128):
            test_row = np.roll(shifted_data[y], -shift, axis=0)
            diff = np.sum(np.abs(orig_data[y] - test_row))

            if diff == 0:
                row_shifts.append(shift)
                match_found = True
                break

        if not match_found:
            print(f"[!] Error: No exact match found for row {y}. Use PNGs!")
            sys.exit(1)

    boundaries = []
    for y in range(1, h):
        if row_shifts[y] != row_shifts[y-1]:
            boundaries.append(y)

    distances = [boundaries[i] - boundaries[i-1] for i in range(1, len(boundaries))]
    strip_height = min(distances) if distances else h
    print(f"[*] Deduced strip height: {strip_height} pixels")

    recovered_flag = ""
    for y in range(0, h, strip_height):
        shift_val = row_shifts[y]

        # Stop if we hit the unshifted remainder pixels at the bottom
        if shift_val == 0 and y >= h - (h % strip_height):
            break

        char = chr(shift_val)
        recovered_flag += char

        # Stop exactly when the CTF flag format closes
        if char == '}':
            break

    print(f"[+] Recovered Flag: {recovered_flag}")

if __name__ == "__main__":
    solve_caesar2("bliss.png", "bliss_shifted.png")
