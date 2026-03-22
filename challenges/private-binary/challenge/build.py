import os
import subprocess

def rc4_encrypt(key, data):
    """Standard RC4 encryption algorithm"""
    S = list(range(256))
    j = 0
    out = bytearray()

    # Key-scheduling algorithm (KSA)
    for i in range(256):
        j = (j + S[i] + key[i % len(key)]) % 256
        S[i], S[j] = S[j], S[i]

    # Pseudo-random generation algorithm (PRGA)
    i = j = 0
    for byte in data:
        i = (i + 1) % 256
        j = (j + S[i]) % 256
        S[i], S[j] = S[j], S[i]
        out.append(byte ^ S[(S[i] + S[j]) % 256])

    return out

def build():
    print("[*] Assembling flat binary...")
    # Compile to flat binary format using nasm
    subprocess.run(["nasm", "-f", "bin", "-o", "flag.flat", "flag.asm"], check=True)

    with open("flag.flat", "rb") as f:
        raw_machine_code = f.read()

    print(f"[*] Compiled binary size: {len(raw_machine_code)} bytes")

    print("[*] Encrypting payload with RC4...")
    # Our secret kernel module key
    rc4_key = b"BSIDES_SF_2026"
    encrypted_payload = rc4_encrypt(rc4_key, raw_machine_code)

    # Ensure distfiles directory exists
    os.makedirs("../distfiles", exist_ok=True)

    dist_path = "../distfiles/flag.enc"
    with open(dist_path, "wb") as f:
        f.write(encrypted_payload)

    print(f"[+] Success! Encrypted flat binary saved to {dist_path}")

    # Clean up the intermediate unencrypted file
    os.remove("flag.flat")

if __name__ == "__main__":
    build()
