import os
import struct

def build_stubborn_elf():
    print("[*] Compiling stubborn.c...")
    # Compile the standard binary
    os.system("gcc -O2 stubborn.c -o stubborn")

    # Read the valid ELF bytes
    with open("stubborn", "rb") as f:
        data = bytearray(f.read())

    # The flag we want to hide
    flag = b"CTF{3lf_h34d3rs_4r3_m3r3_sugg3st10ns}"

    # A magic byte sequence so our solver can programmatically find the payload
    magic = b"\xDE\xAD\xBE\xEF\xCA\xFE\xBA\xBE"

    # XOR the flag by 0x42 so 'strings' won't easily find it
    xored_flag = bytes([b ^ 0x42 for b in flag])

    # Append the hidden data to the very end of the ELF
    data += magic + xored_flag

    print("[*] Corrupting ELF headers...")
    # In a 64-bit ELF, e_shoff (Section Header Offset) is at offset 0x28 (40 bytes)
    # We overwrite it with 0xFFFFFFFFFFFFFFFF to break analysis tools
    struct.pack_into("<Q", data, 0x28, 0xFFFFFFFFFFFFFFFF)

    # e_shnum (Number of Section Headers) is at offset 0x3C (60 bytes)
    # We overwrite it with 0xFFFF
    struct.pack_into("<H", data, 0x3C, 0xFFFF)

    # Ensure distfiles directory exists
    os.makedirs("../distfiles", exist_ok=True)

    # Save the corrupted binary
    dist_path = "../distfiles/stubborn"
    with open(dist_path, "wb") as f:
        f.write(data)

    # Make it executable
    os.chmod(dist_path, 0o755)

    # Clean up the intermediate uncorrupted binary
    os.remove("stubborn")
    print(f"[+] Success! Corrupted artifact saved to {dist_path}")

if __name__ == "__main__":
    build_stubborn_elf()
