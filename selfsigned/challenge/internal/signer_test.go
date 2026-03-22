package internal

import (
	"bytes"
	"log/slog"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"

	"golang.org/x/crypto/ed25519"
)

func testLogging(t *testing.T) {
	t.Helper()
	handler := slog.NewTextHandler(t.Output(), &slog.HandlerOptions{Level: slog.LevelDebug})
	oldLogger := defaultLog
	defaultLog = slog.New(handler)
	t.Cleanup(func() {
		defaultLog = oldLogger
	})
}

func TestELFSigner(t *testing.T) {
	for _, name := range []string{"testc.elf", "testc_stripped.elf", "testgo_amd64.elf", "testgo_arm64.elf"} {
		t.Run(strings.ReplaceAll(name, ".", "_"), func(t *testing.T) {
			testLogging(t)
			testSingleFile(t, name)
		})
	}
}

func testSingleFile(t *testing.T, name string) {
	// Read the test ELF file
	elfPath := filepath.Join("testdata", name)
	elfData, err := os.ReadFile(elfPath)
	if err != nil {
		t.Fatalf("failed to read test ELF file: %v", err)
	}

	skip_signing_tests := false
	buf := bytes.NewReader(elfData)
	if _, native, err := getTarget(buf); err != nil {
		t.Fatalf("unable to get gnu triple for %s", name)
	} else if !native {
		signer, err := NewELFSigner()
		if err != nil {
			t.Fatalf("could not construct ELFSigner")
		}
		oc, err := signer.getObjcopy(buf)
		cmd := exec.Command(oc, name)
		if err := cmd.Run(); err != nil {
			t.Logf("skipping signing tests due to objcopy error: %s", err)
			skip_signing_tests = true
		}
	}

	// Create a temporary directory for test artifacts
	tmpDir, err := os.MkdirTemp("", "elfsigner_test_*")
	if err != nil {
		t.Fatalf("failed to create temp directory: %v", err)
	}
	defer os.RemoveAll(tmpDir)

	// Test 1: Generate key pair
	t.Run("GenerateKeyPair", func(t *testing.T) {
		var pubBuf, privBuf bytes.Buffer
		signer, _ := NewELFSigner()
		if err := signer.GenerateKeyPair(&pubBuf, &privBuf); err != nil {
			t.Fatalf("failed to generate key pair: %v", err)
		}

		// Verify prefixes are present
		if !bytes.HasPrefix(pubBuf.Bytes(), []byte(Ed25519PublicPrefix)) {
			t.Errorf("public key missing expected prefix")
		}
		if !bytes.HasPrefix(privBuf.Bytes(), []byte(Ed25519PrivatePrefix)) {
			t.Errorf("private key missing expected prefix")
		}

		// Verify keys can be loaded
		pubKeyBytes, _ := Base64Decode(pubBuf.Bytes()[len(Ed25519PublicPrefix):])
		privKeyBytes, _ := Base64Decode(privBuf.Bytes()[len(Ed25519PrivatePrefix):])

		signer2, _ := NewELFSigner()
		if err := signer2.SetPublicKey(pubKeyBytes); err != nil {
			t.Errorf("failed to set public key: %v", err)
		}
		if err := signer2.SetPrivateKey(privKeyBytes); err != nil {
			t.Errorf("failed to set private key: %v", err)
		}
	})

	if skip_signing_tests {
		t.Skipf("Skipping remaining.")
	}

	// Test 2: Sign and verify a valid ELF file
	t.Run("SignAndVerify", func(t *testing.T) {
		// Generate keys
		var pubBuf, privBuf bytes.Buffer
		signer, _ := NewELFSigner()
		if err := signer.GenerateKeyPair(&pubBuf, &privBuf); err != nil {
			t.Fatalf("failed to generate key pair: %v", err)
		}

		// Sign the ELF data
		signedData, err := signer.SignBinary(elfData)
		if err != nil {
			t.Fatalf("failed to sign ELF: %v", err)
		}

		// Verify the signed data
		verifier, err := NewELFSigner(withPublicKeyFile(&pubBuf))
		if err != nil {
			t.Fatalf("failed creating verifier: %s", err)
		}
		if err := verifier.VerifyBinary(signedData); err != nil {
			t.Errorf("verification failed for signed data: %v", err)
		}
	})

	// Test 3: Verification fails for tampered data
	t.Run("TamperDetection", func(t *testing.T) {
		// Generate keys
		var pubBuf, privBuf bytes.Buffer
		signer, _ := NewELFSigner()
		if err := signer.GenerateKeyPair(&pubBuf, &privBuf); err != nil {
			t.Fatalf("failed to generate key pair: %v", err)
		}

		// Sign the ELF data
		signedData, err := signer.SignBinary(elfData)
		if err != nil {
			t.Fatalf("failed to sign ELF: %v", err)
		}

		// Tamper with the signed data - modify a byte
		signedData[10] ^= 0xFF

		// Verification should fail
		verifier, err := NewELFSigner(withPublicKeyFile(&pubBuf))
		if err != nil {
			t.Fatalf("failed creating verifier: %s", err)
		}
		if err := verifier.VerifyBinary(signedData); err == nil {
			t.Error("verification should have failed for tampered data")
		} else {
			t.Logf("correctly detected tampering: %v", err)
		}
	})

	// Test 4: Verification fails with wrong public key
	t.Run("WrongPublicKey", func(t *testing.T) {
		// Generate first key pair for signing
		var signPubBuf, signPrivBuf bytes.Buffer
		signer, _ := NewELFSigner()
		if err := signer.GenerateKeyPair(&signPubBuf, &signPrivBuf); err != nil {
			t.Fatalf("failed to generate signing key pair: %v", err)
		}

		// Sign the ELF data
		signedData, err := signer.SignBinary(elfData)
		if err != nil {
			t.Fatalf("failed to sign ELF: %v", err)
		}

		// Generate a different key pair for verification
		var verifyPubBuf, verifyPrivBuf bytes.Buffer
		verifier, _ := NewELFSigner()
		if err := verifier.GenerateKeyPair(&verifyPubBuf, &verifyPrivBuf); err != nil {
			t.Fatalf("failed to generate verification key pair: %v", err)
		}

		// Try to verify with wrong public key
		if err := verifier.VerifyBinary(signedData); err == nil {
			t.Error("verification should have failed with wrong public key")
		} else {
			t.Logf("correctly rejected wrong public key: %v", err)
		}
	})

	// Test 5: SignFile with io.ReaderAt and io.Writer
	t.Run("SignFile", func(t *testing.T) {
		// Generate keys
		var pubBuf, privBuf bytes.Buffer
		signer, _ := NewELFSigner()
		if err := signer.GenerateKeyPair(&pubBuf, &privBuf); err != nil {
			t.Fatalf("failed to generate key pair: %v", err)
		}

		// Use SignFile with bytes.Reader (implements io.ReaderAt)
		rdr := bytes.NewReader(elfData)
		var signedBuf bytes.Buffer
		if err := signer.SignFile(rdr, &signedBuf); err != nil {
			t.Fatalf("failed to sign ELF via SignFile: %v", err)
		}

		// Verify the result
		verifier, err := NewELFSigner(withPublicKeyFile(&pubBuf))
		if err != nil {
			t.Fatalf("failed creating verifier: %s", err)
		}
		if err := verifier.VerifyBinary(signedBuf.Bytes()); err != nil {
			t.Errorf("verification failed for SignFile output: %v", err)
		}
	})

	// Test 6: Write signed file to disk and verify
	t.Run("SignFileToDisk", func(t *testing.T) {
		// Generate keys
		var pubBuf, privBuf bytes.Buffer
		signer, _ := NewELFSigner()
		if err := signer.GenerateKeyPair(&pubBuf, &privBuf); err != nil {
			t.Fatalf("failed to generate key pair: %v", err)
		}

		// Sign and write to file
		rdr := bytes.NewReader(elfData)
		signedPath := filepath.Join(tmpDir, "signed.elf")
		signedFile, err := os.Create(signedPath)
		if err != nil {
			t.Fatalf("failed to create signed file: %v", err)
		}
		if err := signer.SignFile(rdr, signedFile); err != nil {
			signedFile.Close()
			t.Fatalf("failed to sign ELF to file: %v", err)
		}
		signedFile.Close()

		// Read back and verify
		signedData, err := os.ReadFile(signedPath)
		if err != nil {
			t.Fatalf("failed to read signed file: %v", err)
		}

		verifier, err := NewELFSigner(withPublicKeyFile(&pubBuf))
		if err != nil {
			t.Fatalf("failed creating verifier: %s", err)
		}
		if err := verifier.VerifyBinary(signedData); err != nil {
			t.Errorf("verification failed for signed file on disk: %v", err)
		}
	})

	// Test 7: Verify tamper detection on file written to disk
	t.Run("TamperDetectionOnDisk", func(t *testing.T) {
		// Generate keys
		var pubBuf, privBuf bytes.Buffer
		signer, _ := NewELFSigner()
		if err := signer.GenerateKeyPair(&pubBuf, &privBuf); err != nil {
			t.Fatalf("failed to generate key pair: %v", err)
		}

		// Sign and write to file
		rdr := bytes.NewReader(elfData)
		signedPath := filepath.Join(tmpDir, "signed_tamper.elf")
		signedFile, err := os.Create(signedPath)
		if err != nil {
			t.Fatalf("failed to create signed file: %v", err)
		}
		if err := signer.SignFile(rdr, signedFile); err != nil {
			signedFile.Close()
			t.Fatalf("failed to sign ELF to file: %v", err)
		}
		signedFile.Close()

		// Tamper with the file
		tamperedData, err := os.ReadFile(signedPath)
		if err != nil {
			t.Fatalf("failed to read signed file: %v", err)
		}
		tamperedData[20] ^= 0xFF
		if err := os.WriteFile(signedPath, tamperedData, 0644); err != nil {
			t.Fatalf("failed to write tampered file: %v", err)
		}

		// Open the file for verification (implements io.ReaderAt)
		tamperedFile, err := os.Open(signedPath)
		if err != nil {
			t.Fatalf("failed to open tampered file: %v", err)
		}
		defer tamperedFile.Close()

		verifier, err := NewELFSigner(withPublicKeyFile(&pubBuf))
		if err != nil {
			t.Fatalf("failed creating verifier: %s", err)
		}
		if err := verifier.VerifyFile(tamperedFile); err == nil {
			t.Error("verification should have failed for tampered file on disk")
		} else {
			t.Logf("correctly detected tampering on disk: %v", err)
		}
	})
}

func TestSetPrivateKeyErrors(t *testing.T) {
	testLogging(t)
	tests := []struct {
		name  string
		key   []byte
		exact bool
	}{
		{"nil key", nil, false},
		{"empty key", []byte{}, false},
		{"too short key", make([]byte, ed25519.PrivateKeySize-1), false},
		{"too long key", make([]byte, ed25519.PrivateKeySize+1), false},
		{"exact size key", make([]byte, ed25519.PrivateKeySize), true},
	}

	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			signer, _ := NewELFSigner()
			err := signer.SetPrivateKey(tt.key)
			if tt.exact {
				if err != nil {
					t.Errorf("unexpected error for exact size key: %v", err)
				}
			} else {
				if err == nil {
					t.Error("expected error for invalid key size")
				}
			}
		})
	}
}

func TestSetPublicKeyErrors(t *testing.T) {
	testLogging(t)
	tests := []struct {
		name  string
		key   []byte
		exact bool
	}{
		{"nil key", nil, false},
		{"empty key", []byte{}, false},
		{"too short key", make([]byte, ed25519.PublicKeySize-1), false},
		{"too long key", make([]byte, ed25519.PublicKeySize+1), false},
		{"exact size key", make([]byte, ed25519.PublicKeySize), true},
	}

	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			signer, _ := NewELFSigner()
			err := signer.SetPublicKey(tt.key)
			if tt.exact {
				if err != nil {
					t.Errorf("unexpected error for exact size key: %v", err)
				}
			} else {
				if err == nil {
					t.Error("expected error for invalid key size")
				}
			}
		})
	}
}

func TestSetPrivateKeyWithPrefix(t *testing.T) {
	testLogging(t)

	// Generate a key pair first
	var pubBuf, privBuf bytes.Buffer
	signer, _ := NewELFSigner()
	if err := signer.GenerateKeyPair(&pubBuf, &privBuf); err != nil {
		t.Fatalf("failed to generate key pair: %v", err)
	}

	// Extract the raw key bytes
	privKeyBytes, err := Base64Decode(privBuf.Bytes()[len(Ed25519PrivatePrefix):])
	if err != nil {
		t.Fatalf("failed to decode private key: %v", err)
	}

	// Test 1: SetPrivateKey with raw key bytes (should still work)
	t.Run("raw_key_bytes", func(t *testing.T) {
		signer2, _ := NewELFSigner()
		if err := signer2.SetPrivateKey(privKeyBytes); err != nil {
			t.Errorf("failed to set private key with raw bytes: %v", err)
		}
	})

	// Test 2: SetPrivateKey with prefixed and encoded key (new functionality)
	t.Run("prefixed_encoded_key", func(t *testing.T) {
		signer2, _ := NewELFSigner()
		if err := signer2.SetPrivateKey(privBuf.Bytes()); err != nil {
			t.Errorf("failed to set private key with prefixed encoded bytes: %v", err)
		}
	})

	// Test 3: SetPrivateKey with invalid base64 in prefixed key
	t.Run("invalid_base64", func(t *testing.T) {
		signer2, _ := NewELFSigner()
		invalidKey := []byte(Ed25519PrivatePrefix + "!!!invalid!!!")
		err := signer2.SetPrivateKey(invalidKey)
		if err == nil {
			t.Error("expected error for invalid base64 in prefixed key")
		}
	})
}

func TestSetPublicKeyWithPrefix(t *testing.T) {
	testLogging(t)

	// Generate a key pair first
	var pubBuf, privBuf bytes.Buffer
	signer, _ := NewELFSigner()
	if err := signer.GenerateKeyPair(&pubBuf, &privBuf); err != nil {
		t.Fatalf("failed to generate key pair: %v", err)
	}

	// Extract the raw key bytes
	pubKeyBytes, err := Base64Decode(pubBuf.Bytes()[len(Ed25519PublicPrefix):])
	if err != nil {
		t.Fatalf("failed to decode public key: %v", err)
	}

	// Test 1: SetPublicKey with raw key bytes (should still work)
	t.Run("raw_key_bytes", func(t *testing.T) {
		signer2, _ := NewELFSigner()
		if err := signer2.SetPublicKey(pubKeyBytes); err != nil {
			t.Errorf("failed to set public key with raw bytes: %v", err)
		}
	})

	// Test 2: SetPublicKey with prefixed and encoded key (new functionality)
	t.Run("prefixed_encoded_key", func(t *testing.T) {
		signer2, _ := NewELFSigner()
		if err := signer2.SetPublicKey(pubBuf.Bytes()); err != nil {
			t.Errorf("failed to set public key with prefixed encoded bytes: %v", err)
		}
	})

	// Test 3: SetPublicKey with invalid base64 in prefixed key
	t.Run("invalid_base64", func(t *testing.T) {
		signer2, _ := NewELFSigner()
		invalidKey := []byte(Ed25519PublicPrefix + "!!!invalid!!!")
		err := signer2.SetPublicKey(invalidKey)
		if err == nil {
			t.Error("expected error for invalid base64 in prefixed key")
		}
	})
}

func TestSetKeysWithPrefixIntegration(t *testing.T) {
	testLogging(t)

	// Generate a key pair
	var pubBuf, privBuf bytes.Buffer
	signer, _ := NewELFSigner()
	if err := signer.GenerateKeyPair(&pubBuf, &privBuf); err != nil {
		t.Fatalf("failed to generate key pair: %v", err)
	}

	// Create a new signer and set keys using prefixed+encoded format
	signer2, _ := NewELFSigner()
	if err := signer2.SetPublicKey(pubBuf.Bytes()); err != nil {
		t.Fatalf("failed to set public key: %v", err)
	}
	if err := signer2.SetPrivateKey(privBuf.Bytes()); err != nil {
		t.Fatalf("failed to set private key: %v", err)
	}

	// Verify that the keys were set correctly by checking the public key matches
	if !bytes.Equal(signer.pubKey, signer2.pubKey) {
		t.Error("public keys do not match after setting with prefixed format")
	}
}
