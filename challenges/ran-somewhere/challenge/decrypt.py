#!/usr/bin/env python3
"""
Decryption script for RSA-OAEP encrypted AES-256-CBC data.

Usage: python decrypt.py <data_file> <private_key_file>

Data file format:
  Line 1: Base64 encoded RSA-OAEP encrypted AES key
  Line 2: Base64 encoded AES IV
  Line 3: Base64 encoded AES-256-CBC encrypted data
"""

import sys
import base64
import argparse
from pathlib import Path


def load_private_key(key_path: str):
    """Load PEM-encoded RSA private key from file."""
    try:
        with open(key_path, 'rb') as f:
            key_data = f.read()

        from Crypto.PublicKey import RSA
        private_key = RSA.import_key(key_data)
        return private_key
    except FileNotFoundError:
        raise ValueError(f"Private key file not found: {key_path}")
    except ValueError as e:
        raise ValueError(f"Invalid RSA private key: {e}")


def read_data_file(data_path: str) -> tuple[bytes, bytes, bytes]:
    """Read and decode the data file."""
    try:
        with open(data_path, 'r') as f:
            lines = f.readlines()

        if len(lines) < 3:
            raise ValueError(f"Data file must have at least 3 lines, got {len(lines)}")

        # Strip whitespace and decode base64
        encrypted_aes_key_b64 = lines[0].strip()
        aes_iv_b64 = lines[1].strip()
        encrypted_data_b64 = lines[2].strip()

        encrypted_aes_key = base64.b64decode(encrypted_aes_key_b64)
        aes_iv = base64.b64decode(aes_iv_b64)
        encrypted_data = base64.b64decode(encrypted_data_b64)

        return encrypted_aes_key, aes_iv, encrypted_data
    except FileNotFoundError:
        raise ValueError(f"Data file not found: {data_path}")
    except base64.binascii.Error as e:
        raise ValueError(f"Invalid base64 encoding in data file: {e}")


def decrypt_aes_key(private_key, encrypted_aes_key: bytes) -> bytes:
    """Decrypt AES key using RSA-OAEP."""
    from Crypto.Cipher import PKCS1_OAEP

    try:
        cipher_rsa = PKCS1_OAEP.new(private_key)
        aes_key = cipher_rsa.decrypt(encrypted_aes_key)
        return aes_key
    except ValueError as e:
        raise ValueError(f"RSA decryption failed (likely wrong key or corrupted data): {e}")


def decrypt_data(aes_key: bytes, aes_iv: bytes, encrypted_data: bytes) -> bytes:
    """Decrypt data using AES-256-CBC."""
    from Crypto.Cipher import AES

    try:
        # Validate key length for AES-256
        if len(aes_key) != 32:
            raise ValueError(f"AES key must be 32 bytes for AES-256, got {len(aes_key)} bytes")

        # Validate IV length for AES-CBC
        if len(aes_iv) != 16:
            raise ValueError(f"AES IV must be 16 bytes, got {len(aes_iv)} bytes")

        cipher_aes = AES.new(aes_key, AES.MODE_CBC, aes_iv)
        decrypted_data = cipher_aes.decrypt(encrypted_data)

        return decrypted_data
    except ValueError as e:
        raise ValueError(f"AES decryption failed: {e}")


def main():
    parser = argparse.ArgumentParser(
        description='Decrypt RSA-OAEP encrypted AES-256-CBC data'
    )
    parser.add_argument('data_file', help='Path to the encrypted data file')
    parser.add_argument('key_file', help='Path to the PEM-encoded RSA private key')
    parser.add_argument('-v', '--verbose', action='store_true', help='Enable verbose output')

    args = parser.parse_args()

    try:
        # Load private key
        if args.verbose:
            print(f"Loading private key from: {args.key_file}", file=sys.stderr)
        private_key = load_private_key(args.key_file)

        if args.verbose:
            print(f"Key size: {private_key.size_in_bits()} bits", file=sys.stderr)

        # Read data file
        if args.verbose:
            print(f"Reading data file: {args.data_file}", file=sys.stderr)
        encrypted_aes_key, aes_iv, encrypted_data = read_data_file(args.data_file)

        if args.verbose:
            print(f"Encrypted AES key size: {len(encrypted_aes_key)} bytes", file=sys.stderr)
            print(f"AES IV size: {len(aes_iv)} bytes", file=sys.stderr)
            print(f"Encrypted data size: {len(encrypted_data)} bytes", file=sys.stderr)

        # Decrypt AES key
        if args.verbose:
            print("Decrypting AES key...", file=sys.stderr)
        aes_key = decrypt_aes_key(private_key, encrypted_aes_key)

        if args.verbose:
            print(f"AES key size: {len(aes_key)} bytes", file=sys.stderr)
            print(f"AES key bytes: {aes_key.hex()}", file=sys.stderr)

        # Decrypt data
        if args.verbose:
            print("Decrypting data...", file=sys.stderr)
        decrypted_data = decrypt_data(aes_key, aes_iv, encrypted_data)

        # Remove PKCS#7 padding if present
        padding_len = decrypted_data[-1]
        if padding_len > 0 and padding_len <= 16:
            # Verify padding
            if all(decrypted_data[-i] == padding_len for i in range(1, padding_len + 1)):
                decrypted_data = decrypted_data[:-padding_len]

        # Print decrypted data
        print(decrypted_data.decode('utf-8', errors='replace'))

    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Unexpected error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
