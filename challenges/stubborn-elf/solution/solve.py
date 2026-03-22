import os

def solve():
    target_file = "../distfiles/stubborn"

    if not os.path.exists(target_file):
        print(f"[!] Could not find {target_file}. Did you run build.py?")
        return

    with open(target_file, "rb") as f:
        data = f.read()

    # Search for the magic byte sequence we used to mark the start of our section
    magic = b"\xDE\xAD\xBE\xEF\xCA\xFE\xBA\xBE"
    idx = data.find(magic)

    if idx == -1:
        print("[-] Magic signature not found in binary!")
        return

    print(f"[*] Found hidden payload at offset {hex(idx)}")

    # Extract the XOR'd flag directly after the magic bytes
    xored_flag = data[idx + len(magic):]

    # Reverse the XOR (0x42)
    flag = bytes([b ^ 0x42 for b in xored_flag]).decode()

    print(f"[+] Exploit successful! Flag: {flag}")

if __name__ == "__main__":
    solve()
