import os
import re

def rc4_decrypt(key, data):
    """Standard RC4 decryption (identical to encryption)"""
    S = list(range(256))
    j = 0
    out = bytearray()

    # KSA
    for i in range(256):
        j = (j + S[i] + key[i % len(key)]) % 256
        S[i], S[j] = S[j], S[i]

    # PRGA
    i = j = 0
    for byte in data:
        i = (i + 1) % 256
        j = (j + S[i]) % 256
        S[i], S[j] = S[j], S[i]
        out.append(byte ^ S[(S[i] + S[j]) % 256])

    return out

def solve():
    target_file = "../distfiles/flag.enc"

    if not os.path.exists(target_file):
        print(f"[!] Could not find {target_file}. Did you run build.py?")
        return

    print(f"[*] Reading encrypted payload from {target_file}...")
    with open(target_file, "rb") as f:
        encrypted_data = f.read()

    # The key extracted from reverse-engineering loader.ko
    rc4_key = b"BSIDES_SF_2026"

    print("[*] Decrypting payload using extracted RC4 key...")
    decrypted_data = rc4_decrypt(rc4_key, encrypted_data)

    # Optional: Save the decrypted flat binary so the user could run `ndisasm -b 64 flag.decrypted`
    with open("flag.decrypted", "wb") as f:
        f.write(decrypted_data)
    print("[*] Saved raw decrypted machine code to 'flag.decrypted' for analysis.")

    # Search the decrypted machine code for the flag string
    print("[*] Scanning decrypted machine code for flag format...")
    match = re.search(rb"CTF\{[^}]+\}", decrypted_data)

    if match:
        flag = match.group(0).decode('utf-8')
        print(f"\n[+] Exploit successful! Found flag: {flag}")
    else:
        print("\n[-] Flag not found in decrypted data.")

if __name__ == "__main__":
    solve()
