import numpy as np
from PIL import Image

def encode_caesar2(original_path, output_path, flag):
    img = Image.open(original_path).convert("RGB")
    data = np.array(img)
    h, w, c = data.shape
    
    # Start with an exact copy so remainder pixels at the bottom remain untouched
    encoded_data = np.copy(data) 
    flag_len = len(flag)
    strip_height = h // flag_len
    
    print(f"[*] Encoding {flag_len} characters. Strip height will be {strip_height} pixels.")
    
    for i, char in enumerate(flag):
        shift = ord(char)
        start_y = i * strip_height
        end_y = (i + 1) * strip_height # Strict boundary, no longer extending to 'h'
        
        for y in range(start_y, end_y):
            encoded_data[y] = np.roll(data[y], shift, axis=0)
            
    encoded_img = Image.fromarray(encoded_data)
    encoded_img.save(output_path)
    print(f"[*] Saved exact Caesar 2 to {output_path}")

if __name__ == "__main__":
    actual_flag = "CTF{math$_1s_bl1$$}"
    encode_caesar2("bliss.png", "bliss_shifted.png", flag=actual_flag)
