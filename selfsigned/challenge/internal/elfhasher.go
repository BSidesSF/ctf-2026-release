package internal

import (
	"bytes"
	"crypto/sha256"
	"debug/elf"
	"encoding/binary"
	"encoding/hex"
	"errors"
	"fmt"
	"hash"
	"io"
	"log/slog"

	"github.com/fxamacker/cbor/v2"
)

// HashResult is a private structure containing the raw file header and section hashes.
// It can be Marshaled/Unmarshaled by CBOR.
type hashResult struct {
	RawFileHeader  []byte            `cbor:"1"`
	SectionHashes  map[string][]byte `cbor:"2"`
	SectionHeaders map[string][]byte `cbor:"3"`
}

// ErrNotELF is returned when the input is not a valid ELF file.
var ErrNotELF = errors.New("not a valid ELF file")

var cborEncoder cbor.EncMode

// ELFHasher wraps a debug/elf.File and provides methods for hashing ELF content.
type ELFHasher struct {
	file             *elf.File
	r                io.ReaderAt
	result           *hashResult
	hashFactory      func() hash.Hash
	order            binary.ByteOrder
	class            elf.Class
	sectionHeaderOff uint64
	log              *slog.Logger
}

// NewELFHasher creates a new ELFHasher from an io.ReaderAt.
// It returns ErrNotELF if the input is not a valid ELF file.
func NewELFHasher(r io.ReaderAt) (*ELFHasher, error) {
	file, err := elf.NewFile(r)
	if err != nil {
		return nil, &ELFError{err: err, msg: "failed to parse ELF file"}
	}
	rv := &ELFHasher{
		file: file,
		r:    r,
		result: &hashResult{
			SectionHashes:  make(map[string][]byte),
			SectionHeaders: make(map[string][]byte),
		},
		hashFactory: sha256.New,
		order:       file.ByteOrder,
		class:       file.Class,
		log:         defaultLog,
	}
	header, err := rv.FileHeader()
	if err != nil {
		return nil, &ELFError{err: err, msg: "could not get header"}
	}
	rv.result.RawFileHeader = header

	// Calculate section header offset from raw file header
	// For 64-bit ELF: e_shoff is at offset 40 (8 bytes)
	// For 32-bit ELF: e_shoff is at offset 32 (4 bytes)
	if rv.class == elf.ELFCLASS64 {
		rv.sectionHeaderOff = rv.order.Uint64(header[40:48])
	} else {
		rv.sectionHeaderOff = uint64(rv.order.Uint32(header[32:36]))
	}

	return rv, nil
}

func (h *ELFHasher) Hash() ([]byte, error) {
	headerDump := hex.Dump(h.result.RawFileHeader)
	hsum := sha256.Sum256(h.result.RawFileHeader)
	h.log.Debug("Starting hash", "rawheader", headerDump, "h", hex.EncodeToString(hsum[:]))
	// add sections
	if err := h.forEachSection(h.processSection); err != nil {
		return nil, err
	}

	h.log.Debug("result struct", "result", h.result)

	// encode and hash
	data, err := cborEncoder.Marshal(h.result)
	if err != nil {
		return nil, &ELFError{err: err, msg: "marshal failed"}
	}
	hasher := h.hashFactory()
	if _, err := hasher.Write(data); err != nil {
		return nil, &ELFError{err: err, msg: "hash failed"}
	}
	sum := hasher.Sum(nil)
	h.log.Debug("hash complete", "sections", len(h.result.SectionHeaders), "hash", hex.EncodeToString(sum), "datalen", len(data))
	return sum, nil
}

// ELFError wraps errors from debug/elf operations.
type ELFError struct {
	err error
	msg string
}

func (e *ELFError) Error() string {
	return e.msg + ": " + e.err.Error()
}

func (e *ELFError) Unwrap() error {
	return e.err
}

// Is checks if the target error is ErrNotELF.
func (e *ELFError) Is(target error) bool {
	return target == ErrNotELF
}

// sectionCallback is a callback function for iterating over ELF sections.
type sectionCallback func(int, *elf.Section) error

// forEachSection iterates over all sections in the ELF file and calls the callback.
func (h *ELFHasher) forEachSection(cb sectionCallback) error {
	for i, section := range h.file.Sections {
		if err := cb(i, section); err != nil {
			return err
		}
	}
	return nil
}

// FileHeader returns the serialized bytes of the ELF file header.
func (h *ELFHasher) FileHeader() ([]byte, error) {
	// Read the first bytes to determine ELF class (32-bit or 64-bit)
	buf := make([]byte, 64)
	_, err := h.r.ReadAt(buf, 0)
	if err != nil {
		return nil, &ELFError{err: err, msg: "failed to read file header"}
	}
	// Determine header size based on ELF class
	// 64-bit ELF header is 64 bytes, 32-bit is 52 bytes
	// We only care about up through e_entry though
	headerSize := 64
	if elf.Class(buf[elf.EI_CLASS]) == elf.ELFCLASS32 {
		headerSize = 52
	}
	return buf[:headerSize], nil
}

// decide if we should include this section in our hashes
// if so, add the hash of the section to the results
func (h *ELFHasher) processSection(idx int, s *elf.Section) error {
	// unallocated section
	if (s.Flags & elf.SHF_ALLOC) == 0 {
		return nil
	}

	name := s.Name
	header, err := h.SerializeSection(s, idx)
	if err != nil {
		return err
	}
	h.result.SectionHeaders[name] = header

	// Which ones have content?
	if s.Type == elf.SHT_NOBITS {
		return nil
	}

	hasher := h.hashFactory()
	data, err := s.Data()
	if err != nil {
		return &ELFError{err: err, msg: "failed getting section data"}
	}
	if _, err = hasher.Write(data); err != nil {
		return &ELFError{err: err, msg: "hash failed"}
	}
	h.result.SectionHashes[name] = hasher.Sum(nil)
	h.log.Debug("hashed section", "name", name, "hash", hex.EncodeToString(h.result.SectionHashes[name]))
	return nil
}

func (h *ELFHasher) SerializeSection(s *elf.Section, index int) ([]byte, error) {
	h.log.Debug("serializing section", "name", s.Name, "index", index, "header", s.SectionHeader)
	if h.class == elf.ELFCLASS64 {
		return h.SerializeSection64(s, index)
	}
	return h.SerializeSection32(s, index)
}

// SerializeSection64 serializes a 64-bit ELF section header into bytes.
func (h *ELFHasher) SerializeSection64(s *elf.Section, index int) ([]byte, error) {
	sizeofShdr64 := 64
	shdr := elf.Section64{}
	offset := index * sizeofShdr64

	// Read raw section header data
	data := make([]byte, sizeofShdr64)
	if _, err := h.r.ReadAt(data, int64(h.sectionHeaderOff)+int64(offset)); err != nil {
		return nil, &ELFError{err: err, msg: fmt.Sprintf(
			"failed to read 64-bit section header. offset: %d, index: %d", h.sectionHeaderOff, index)}
	}

	// Parse the raw data into Section64
	if err := binary.Read(bytes.NewReader(data), h.order, &shdr); err != nil {
		return nil, &ELFError{err: err, msg: "failed to parse 64-bit section header"}
	}

	// Serialize the struct back to bytes
	var out bytes.Buffer
	if err := binary.Write(&out, h.order, &shdr); err != nil {
		return nil, &ELFError{err: err, msg: "failed to write 64-bit section header"}
	}
	return out.Bytes(), nil
}

// SerializeSection32 serializes a 32-bit ELF section header into bytes.
func (h *ELFHasher) SerializeSection32(s *elf.Section, index int) ([]byte, error) {
	sizeofShdr32 := 40
	shdr := elf.Section32{}
	offset := index * sizeofShdr32

	// Read raw section header data
	data := make([]byte, sizeofShdr32)
	if _, err := h.r.ReadAt(data, int64(h.sectionHeaderOff)+int64(offset)); err != nil {
		return nil, &ELFError{err: err, msg: "failed to read 32-bit section header"}
	}

	// Parse the raw data into Section32
	if err := binary.Read(bytes.NewReader(data), h.order, &shdr); err != nil {
		return nil, &ELFError{err: err, msg: "failed to parse 32-bit section header"}
	}

	// Serialize the struct back to bytes
	var out bytes.Buffer
	if err := binary.Write(&out, h.order, &shdr); err != nil {
		return nil, &ELFError{err: err, msg: "failed to write 32-bit section header"}
	}
	return out.Bytes(), nil
}

func init() {
	em, err := cbor.CoreDetEncOptions().EncMode()
	if err != nil {
		panic(err)
	}
	cborEncoder = em
}
