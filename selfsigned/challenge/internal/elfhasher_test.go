package internal

import (
	"bytes"
	"debug/elf"
	"os"
	"path/filepath"
	"testing"
)

func TestNewELFHasher(t *testing.T) {
	testLogging(t)

	t.Run("ValidELF", func(t *testing.T) {
		path := filepath.Join("testdata", "testc.elf")
		f, err := os.Open(path)
		if err != nil {
			t.Fatalf("failed to open test file: %v", err)
		}
		defer f.Close()

		hasher, err := NewELFHasher(f)
		if err != nil {
			t.Fatalf("NewELFHasher failed: %v", err)
		}
		if hasher == nil {
			t.Fatal("NewELFHasher returned nil hasher")
		}
	})

	t.Run("InvalidELF", func(t *testing.T) {
		data := []byte("not an elf file")
		r := bytes.NewReader(data)
		_, err := NewELFHasher(r)
		if err == nil {
			t.Fatal("expected error for invalid ELF file, got nil")
		}
	})
}

func TestELFHasher_Hash(t *testing.T) {
	testLogging(t)

	testFiles := []string{
		"testc.elf",
		"testc_stripped.elf",
		"testgo_amd64.elf",
		"testgo_arm64.elf",
	}

	for _, filename := range testFiles {
		t.Run(filename, func(t *testing.T) {
			path := filepath.Join("testdata", filename)
			f, err := os.Open(path)
			if err != nil {
				t.Fatalf("failed to open test file: %v", err)
			}
			defer f.Close()

			hasher, err := NewELFHasher(f)
			if err != nil {
				t.Fatalf("NewELFHasher failed: %v", err)
			}

			hash1, err := hasher.Hash()
			if err != nil {
				t.Fatalf("Hash failed: %v", err)
			}

			if len(hash1) == 0 {
				t.Fatal("Hash returned empty slice")
			}

			// Re-run hash to ensure consistency
			// Note: ELFHasher currently stores results in h.result,
			// and Hash() appends to SectionHashes/Headers via forEachSection.
			// Let's see if it's idempotent or if we need a new hasher.

			f2, _ := os.Open(path)
			defer f2.Close()
			hasher2, _ := NewELFHasher(f2)
			hash2, err := hasher2.Hash()
			if err != nil {
				t.Fatalf("Second Hash failed: %v", err)
			}

			if !bytes.Equal(hash1, hash2) {
				t.Errorf("Hashes not equal for same file %s", filename)
			}
		})
	}
}

func TestELFHasher_FileHeader(t *testing.T) {
	testLogging(t)

	path := filepath.Join("testdata", "testc.elf")
	f, err := os.Open(path)
	if err != nil {
		t.Fatalf("failed to open test file: %v", err)
	}
	defer f.Close()

	hasher, err := NewELFHasher(f)
	if err != nil {
		t.Fatalf("NewELFHasher failed: %v", err)
	}

	header, err := hasher.FileHeader()
	if err != nil {
		t.Fatalf("FileHeader failed: %v", err)
	}

	if len(header) != 64 && len(header) != 52 {
		t.Errorf("Unexpected header size: %d", len(header))
	}

	if !bytes.Equal(header[:4], []byte("\x7fELF")) {
		t.Error("Header does not start with ELF magic")
	}
}

func TestELFHasher_SerializeSection(t *testing.T) {
	testLogging(t)

	path := filepath.Join("testdata", "testc.elf")
	f, err := os.Open(path)
	if err != nil {
		t.Fatalf("failed to open test file: %v", err)
	}
	defer f.Close()

	hasher, err := NewELFHasher(f)
	if err != nil {
		t.Fatalf("NewELFHasher failed: %v", err)
	}

	// Find an allocatable section to test
	var targetSection *elf.Section
	var targetIdx int
	for i, s := range hasher.file.Sections {
		if s.Type != elf.SHT_NOBITS && (s.Flags&elf.SHF_ALLOC) != 0 {
			targetSection = s
			targetIdx = i
			break
		}
	}

	if targetSection == nil {
		t.Skip("No suitable section found for testing SerializeSection")
	}

	data, err := hasher.SerializeSection(targetSection, targetIdx)
	if err != nil {
		t.Fatalf("SerializeSection failed: %v", err)
	}

	expectedSize := 64 // for 64-bit
	if hasher.class == elf.ELFCLASS32 {
		expectedSize = 40
	}

	if len(data) != expectedSize {
		t.Errorf("Expected serialized section size %d, got %d", expectedSize, len(data))
	}
}
