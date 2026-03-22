import numpy as np
from PIL import Image

def encode_caesar1(input_path, output_path, strip_width=10, multiplier=15):
    """
    Slices the image into vertical strips and shifts each strip up/down.

    Parameters:
    - strip_width: The thickness of each vertical column in pixels.
    - multiplier: How far each successive column is shifted vertically.
    """
    img = Image.open(input_path).convert("RGB")
    data = np.array(img)
    h, w, c = data.shape

    # Create an empty array to hold our new image
    encoded_data = np.zeros_like(data)

    # Loop over the x-axis (columns) instead of the y-axis (rows)
    for x in range(w):
        # Determine which vertical strip this column belongs to
        strip_index = x // strip_width

        # Calculate the vertical shift (modulo height, not width)
        shift = (strip_index * multiplier) % h

        # Apply the shift vertically to the entire column
        # data[:, x] grabs all y-pixels for the specific x-column
        encoded_data[:, x] = np.roll(data[:, x], shift, axis=0)

    encoded_img = Image.fromarray(encoded_data)
    encoded_img.save(output_path)
    print(f"[*] Saved Vertical Caesar to {output_path} (Strip Width: {strip_width}, Multiplier: {multiplier})")

if __name__ == "__main__":
    # Test the new vertical shift!
    encode_caesar1("original.jpg", "caesar1.jpg", strip_width=10, multiplier=20)
