package internal

import (
	"bytes"
	"crypto/sha256"
	"crypto/subtle"
	"debug/elf"
	"encoding/base64"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"log/slog"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"

	"github.com/fxamacker/cbor/v2"
	"golang.org/x/crypto/ed25519"
)

const SIG_SECTION_NAME = ".selfsign"

const (
	Ed25519PublicPrefix  = "ed25519:public:"
	Ed25519PrivatePrefix = "ed25519:private:"
)

type DataReader interface {
	io.Reader
	io.ReaderAt
}

type Signer interface {
	SetPrivateKey([]byte) error
	SetPublicKey([]byte) error
	SignBinary([]byte) ([]byte, error)
	SignFile(DataReader, io.Writer) error
	VerifyBinary([]byte) error
	VerifyFile(io.ReaderAt) error
	GenerateKeyPair(io.Writer, io.Writer) error
	GetSignatureInfo(io.ReaderAt) (SignatureInfo, error)
}

type SignatureInfo interface {
	PublicKey() []byte
	ELFHash() []byte
	Signature() []byte
	Validity() string
}

type sigInfo struct {
	data     SignatureData
	validity string
}

// ELFHash implements [SignatureInfo].
func (s *sigInfo) ELFHash() []byte {
	return s.data.ELFHash
}

// PublicKey implements [SignatureInfo].
func (s *sigInfo) PublicKey() []byte {
	return s.data.PublicKey
}

// Signature implements [SignatureInfo].
func (s *sigInfo) Signature() []byte {
	return s.data.Signature
}

// Validity implements [SignatureInfo].
func (s *sigInfo) Validity() string {
	return s.validity
}

type SignatureData struct {
	PublicKey []byte `cbor:"1"`
	ELFHash   []byte `cbor:"2"`
	Signature []byte `cbor:"3"`
}

type ELFSigner struct {
	key    ed25519.PrivateKey
	pubKey ed25519.PublicKey
	log    *slog.Logger
}

var defaultLog = slog.New(slog.DiscardHandler)

func NewELFSigner(opts ...ELFSignerOpt) (*ELFSigner, error) {
	rv := &ELFSigner{
		log: defaultLog,
	}
	for _, o := range opts {
		if err := o(rv); err != nil {
			return nil, err
		}
	}
	return rv, nil
}

type ELFSignerOpt func(s *ELFSigner) error

// SignerOpts contains all option functions for ELFSigner
type OptsSet struct {
	WithPrivateKey     func([]byte) ELFSignerOpt
	WithPrivateKeyFile func(io.Reader) ELFSignerOpt
	WithPublicKey      func([]byte) ELFSignerOpt
	WithPublicKeyFile  func(io.Reader) ELFSignerOpt
	WithLog            func(*slog.Logger) ELFSignerOpt
}

// withPrivateKey sets the private key for the ELFSigner
func withPrivateKey(key []byte) ELFSignerOpt {
	return func(s *ELFSigner) error {
		return s.SetPrivateKey(key)
	}
}

func withPrivateKeyFile(rdr io.Reader) ELFSignerOpt {
	data, readErr := io.ReadAll(rdr)
	return func(s *ELFSigner) error {
		if readErr != nil {
			return readErr
		}
		// Strip prefix - return error if prefix is missing
		keyData := data
		if !bytes.HasPrefix(data, []byte(Ed25519PrivatePrefix)) {
			return fmt.Errorf("missing expected prefix '%s'", Ed25519PrivatePrefix)
		}
		keyData = data[len(Ed25519PrivatePrefix):]
		rawKey, decErr := Base64Decode(keyData)
		if decErr != nil {
			return decErr
		}
		return s.SetPrivateKey(rawKey)
	}
}

// withPublicKey sets the public key for the ELFSigner
func withPublicKey(key []byte) ELFSignerOpt {
	return func(s *ELFSigner) error {
		return s.SetPublicKey(key)
	}
}

func withPublicKeyFile(rdr io.Reader) ELFSignerOpt {
	data, readErr := io.ReadAll(rdr)
	return func(s *ELFSigner) error {
		if readErr != nil {
			return readErr
		}
		// Strip prefix - return error if prefix is missing
		keyData := data
		if !bytes.HasPrefix(data, []byte(Ed25519PublicPrefix)) {
			return fmt.Errorf("missing expected prefix '%s'", Ed25519PublicPrefix)
		}
		keyData = data[len(Ed25519PublicPrefix):]
		rawKey, decErr := Base64Decode(keyData)
		if decErr != nil {
			return decErr
		}
		return s.SetPublicKey(rawKey)
	}
}

func withLog(l *slog.Logger) ELFSignerOpt {
	return func(s *ELFSigner) error {
		if l != nil {
			s.log = l
		} else {
			s.log = slog.New(slog.DiscardHandler)
		}
		return nil
	}
}

var (
	_          Signer  = &ELFSigner{} // verify interface
	SignerOpts OptsSet = OptsSet{
		WithPrivateKey:     withPrivateKey,
		WithPrivateKeyFile: withPrivateKeyFile,
		WithPublicKey:      withPublicKey,
		WithPublicKeyFile:  withPublicKeyFile,
		WithLog:            withLog,
	}
)

func (s *ELFSigner) SetPrivateKey(key []byte) error {
	keyData := key
	// Check if the key begins with the Ed25519 private prefix
	if bytes.HasPrefix(key, []byte(Ed25519PrivatePrefix)) {
		// Remove the prefix and base64 decode the remaining bytes
		keyData = key[len(Ed25519PrivatePrefix):]
		decodedKey, decErr := Base64Decode(keyData)
		if decErr != nil {
			return fmt.Errorf("failed to decode private key: %w", decErr)
		}
		keyData = decodedKey
	}
	keycopy := make([]byte, len(keyData))
	n := copy(keycopy, keyData)
	if n != len(keyData) {
		panic("Copy failed?!")
	}
	if n != ed25519.PrivateKeySize {
		return fmt.Errorf("key size was wrong!")
	}
	s.key = ed25519.PrivateKey(keycopy)
	// Also store the corresponding public key
	if pk, ok := s.key.Public().(ed25519.PublicKey); ok {
		s.pubKey = pk
	} else {
		return fmt.Errorf("failed to extract public key from private key")
	}
	return nil
}

func (s *ELFSigner) SetPublicKey(key []byte) error {
	keyData := key
	// Check if the key begins with the Ed25519 public prefix
	if bytes.HasPrefix(key, []byte(Ed25519PublicPrefix)) {
		// Remove the prefix and base64 decode the remaining bytes
		keyData = key[len(Ed25519PublicPrefix):]
		decodedKey, decErr := Base64Decode(keyData)
		if decErr != nil {
			return fmt.Errorf("failed to decode public key: %w", decErr)
		}
		keyData = decodedKey
	}
	keycopy := make([]byte, len(keyData))
	n := copy(keycopy, keyData)
	if n != len(keyData) {
		panic("Copy failed?!")
	}
	if n != ed25519.PublicKeySize {
		return fmt.Errorf("public key size was wrong!")
	}
	s.pubKey = ed25519.PublicKey(keycopy)
	s.key = nil
	return nil
}

func (s *ELFSigner) SignBinary(data []byte) ([]byte, error) {
	rdr := bytes.NewReader(data)
	buf := &bytes.Buffer{}
	if err := s.SignFile(rdr, buf); err != nil {
		return nil, err
	}
	return buf.Bytes(), nil
}

func makeTempSigData(tmpDir string) (string, int, error) {
	tmpSigPath := filepath.Join(tmpDir, "tmpsig")
	tmpSigFp, err := os.Create(tmpSigPath)
	if err != nil {
		return "", 0, fmt.Errorf("failed creating temp file: %w", err)
	}
	defer tmpSigFp.Close()
	sz := sigSize()
	buf := make([]byte, sz)
	if _, err := tmpSigFp.Write(buf); err != nil {
		return "", 0, fmt.Errorf("failed writing: %w", err)
	}
	return tmpSigPath, sz, nil
}

func (s *ELFSigner) SignFile(r DataReader, w io.Writer) error {
	// Create temporary directory for our files
	tmpDir, err := os.MkdirTemp("", "elfsign*")
	if err != nil {
		return fmt.Errorf("failed to create temp dir: %w", err)
	}
	defer os.RemoveAll(tmpDir)

	// Check if objcopy is available
	// objcopy-multiarch needed to work with foreign architectures
	objcopyPath, err := s.getObjcopy(r)
	if err != nil {
		return fmt.Errorf("objcopy not found in PATH: %w", err)
	}

	// Write ELF data to temp file
	elfPath := filepath.Join(tmpDir, "input.elf")
	elfDataIn, err := io.ReadAll(r)
	if err := os.WriteFile(elfPath, elfDataIn, 0644); err != nil {
		return fmt.Errorf("failed to write elf temp file: %w", err)
	}

	// Copy our input file with a temporary section
	tmpSigPath, sigEstimatedSz, err := makeTempSigData(tmpDir)
	if err != nil {
		return err
	}

	// Use objcopy to add the signature section.
	// This reserves space and ensures our signature does not shift things around.
	// objcopy --add-section .selfsign=<sig_path> <elf_path> <elf_path>
	cmd := exec.Command(objcopyPath, "--add-section", SIG_SECTION_NAME+"="+tmpSigPath, elfPath, elfPath)
	output, err := cmd.CombinedOutput()
	if err != nil {
		return fmt.Errorf("objcopy failed: %s, %w", string(output), err)
	}

	// Read the modified data
	elfData, err := os.ReadFile(elfPath)
	if err != nil {
		return fmt.Errorf("failed reading tmp elf: %w", err)
	}

	// Create a bytes.Reader for hashing (it implements both io.ReaderAt and io.ReadSeeker)
	rdr := bytes.NewReader(elfData)

	filehash, err := s.hashFile(rdr)
	if err != nil {
		return fmt.Errorf("signing failed: %w", err)
	}
	rawsig := ed25519.Sign(s.key, filehash)

	// Compile the signature
	sig := SignatureData{
		Signature: rawsig,
		ELFHash:   filehash,
	}
	// Use the stored pubKey if available, otherwise extract from private key
	if len(s.pubKey) > 0 {
		sig.PublicKey = s.pubKey
	} else if pk, ok := s.key.Public().(ed25519.PublicKey); ok {
		sig.PublicKey = pk
	} else {
		return fmt.Errorf("failed to get public key")
	}

	// Serialize
	buf, err := cborEncoder.Marshal(&sig)
	if err != nil {
		return fmt.Errorf("serialize failed: %w", err)
	}

	if len(buf) != sigEstimatedSz {
		return fmt.Errorf("wrong signature size -- estimated %d, got %d", sigEstimatedSz, len(buf))
	}

	// Write signature data to temp file
	if err := os.WriteFile(tmpSigPath, buf, 0644); err != nil {
		return fmt.Errorf("failed to write sig temp file: %w", err)
	}

	// Use objcopy to modify the section in place
	cmd = exec.Command(objcopyPath, "--update-section", SIG_SECTION_NAME+"="+tmpSigPath, elfPath, elfPath)
	output, err = cmd.CombinedOutput()
	if err != nil {
		return fmt.Errorf("objcopy failed: %s, %w", string(output), err)
	}

	// Read the modified ELF back into the writer
	modifiedElf, err := os.ReadFile(elfPath)
	if err != nil {
		return fmt.Errorf("failed to read modified elf: %w", err)
	}

	_, err = w.Write(modifiedElf)
	if err != nil {
		return fmt.Errorf("failed to write output: %w", err)
	}

	return nil
}

func (s *ELFSigner) VerifyBinary(data []byte) error {
	rdr := bytes.NewReader(data)
	return s.VerifyFile(rdr)
}

func (s *ELFSigner) GetSignature(r io.ReaderAt) (SignatureData, error) {
	var sig SignatureData
	rawSig, err := s.getSignatureData(r)
	if err != nil {
		return sig, err
	}

	// Load data
	if err := cbor.Unmarshal(rawSig, &sig); err != nil {
		return sig, fmt.Errorf("unmarshal sig failed: %w", err)
	}
	return sig, nil
}

func (s *ELFSigner) GetSignatureInfo(r io.ReaderAt) (SignatureInfo, error) {
	sigData, err := s.GetSignature(r)
	sigInfo := &sigInfo{
		data: sigData,
	}
	if err != nil {
		return sigInfo, fmt.Errorf("error getting signature: %w", err)
	}
	if len(s.pubKey) > 0 {
		if err := s.VerifyFile(r); err != nil {
			sigInfo.validity = err.Error()
		} else {
			sigInfo.validity = "VALID"
		}
	} else {
		sigInfo.validity = "No public key available"
	}
	return sigInfo, nil
}

func (s *ELFSigner) VerifyFile(r io.ReaderAt) error {
	filehash, err := s.hashFile(r)
	if err != nil {
		return fmt.Errorf("verify hash failed: %w", err)
	}

	sig, err := s.GetSignature(r)
	if err != nil {
		return err
	}

	// Verify sig
	// Use the stored pubKey if available, otherwise extract from private key
	var pk ed25519.PublicKey
	if len(s.pubKey) > 0 {
		pk = s.pubKey
	} else if s.key != nil {
		if extracted, ok := s.key.Public().(ed25519.PublicKey); ok {
			pk = extracted
		} else {
			return fmt.Errorf("unable to extract public key")
		}
	} else {
		return fmt.Errorf("no public key available for verification")
	}

	if subtle.ConstantTimeCompare(pk, sig.PublicKey) == 0 {
		return fmt.Errorf("wrong public key")
	}
	if subtle.ConstantTimeCompare(filehash, sig.ELFHash) == 0 {
		return fmt.Errorf("hash mismatch between signature (%s) and binary (%s)", hexString(sig.ELFHash), hexString(filehash))
	}
	if !ed25519.Verify(pk, sig.ELFHash, sig.Signature) {
		return fmt.Errorf("invalid signature")
	}
	return nil
}

func (s *ELFSigner) hashFile(rdr io.ReaderAt) ([]byte, error) {
	hasher, err := NewELFHasher(rdr)
	if err != nil {
		return nil, err
	}
	hasher.log = s.log.With("hasher", true)
	filehash, err := hasher.Hash()
	if err != nil {
		return nil, err
	}
	return filehash, nil
}

var ErrSigNotFound = errors.New("signature not found")

func (s *ELFSigner) getSignatureData(rdr io.ReaderAt) ([]byte, error) {
	fp, err := elf.NewFile(rdr)
	if err != nil {
		return nil, err
	}
	for _, s := range fp.Sections {
		if s.Name != SIG_SECTION_NAME {
			continue
		}
		data, err := s.Data()
		if err != nil {
			return nil, err
		}
		return data, nil
	}
	return nil, ErrSigNotFound
}

// GenerateKeyPair generates a new Ed25519 key pair and writes the base64-encoded
// private and public keys to the provided writers with appropriate prefixes.
func (s *ELFSigner) GenerateKeyPair(pubWtr, privWtr io.Writer) error {
	pub, priv, err := ed25519.GenerateKey(nil)
	if err != nil {
		return fmt.Errorf("failed to generate key pair: %w", err)
	}
	s.SetPublicKey(pub)
	s.SetPrivateKey(priv)
	pubEncoded := Base64Encode(pub)
	privEncoded := Base64Encode(priv)
	// Write public key with prefix
	if _, err := pubWtr.Write([]byte(Ed25519PublicPrefix)); err != nil {
		return fmt.Errorf("failed to write public key prefix: %w", err)
	}
	if _, err := pubWtr.Write(pubEncoded); err != nil {
		return fmt.Errorf("failed to write public key: %w", err)
	}
	// Write private key with prefix
	if _, err := privWtr.Write([]byte(Ed25519PrivatePrefix)); err != nil {
		return fmt.Errorf("failed to write private key prefix: %w", err)
	}
	if _, err := privWtr.Write(privEncoded); err != nil {
		return fmt.Errorf("failed to write private key: %w", err)
	}
	return nil
}

func (s *ELFSigner) getSpecificObjcopy(r io.ReaderAt) (string, error) {
	target, native, err := getTarget(r)
	if err != nil {
		return "objcopy", err
	}
	name := "objcopy"
	if !native {
		name = fmt.Sprintf("%s-objcopy", target)
	}
	s.log.Info("objcopy search", "target", target, "name", name)
	return exec.LookPath(name)
}

func (s *ELFSigner) getObjcopy(r io.ReaderAt) (string, error) {
	objcopyPath, err := s.getSpecificObjcopy(r)
	if err != nil {
		objcopyPath, err = exec.LookPath("objcopy-multiarch")
		if err != nil {
			objcopyPath, err = exec.LookPath("objcopy")
		}
	}
	if err != nil {
		return "", fmt.Errorf("objcopy not found in PATH: %w", err)
	}
	s.log.Info("objcopy found", "path", objcopyPath)
	return objcopyPath, nil
}

// only returns reasonably supported targets
// returns gnu triple, whether it matches our host, and possibly error
func getTarget(r io.ReaderAt) (string, bool, error) {
	elffp, err := elf.NewFile(r)
	if err != nil {
		return "", false, err
	}
	// lookup arch
	arch := ""
	isNativeArch := false
	switch elffp.Machine {
	case elf.EM_AARCH64:
		arch = "aarch64"
		isNativeArch = runtime.GOARCH == "arm64"
	case elf.EM_X86_64:
		arch = "x86_64"
		isNativeArch = runtime.GOARCH == "amd64"
	case elf.EM_386:
		arch = "i686"
		isNativeArch = runtime.GOARCH == "x86"
	case elf.EM_ARM:
		arch = "arm"
		isNativeArch = runtime.GOARCH == "arm"
	default:
		return "", false, fmt.Errorf("unsupported architecture: %s", elffp.Machine.String())
	}
	// now abi
	abi := ""
	isNativeAbi := false
	switch elffp.OSABI {
	case elf.ELFOSABI_LINUX, elf.ELFOSABI_NONE:
		abi = "linux-gnu"
		isNativeAbi = runtime.GOOS == "linux"
	default:
		return "", false, fmt.Errorf("unsupported abi: %s", elffp.OSABI.String())
	}
	return fmt.Sprintf("%s-%s", arch, abi), isNativeAbi && isNativeArch, nil
}

// Base64Encode encodes the input byte slice using base64.StdEncoding
// and returns the encoded result as a byte slice.
func Base64Encode(data []byte) []byte {
	if data == nil {
		return nil
	}
	encoded := make([]byte, base64.StdEncoding.EncodedLen(len(data)))
	base64.StdEncoding.Encode(encoded, data)
	return encoded
}

// Base64Decode decodes the input byte slice using base64.StdEncoding
// and returns the decoded result as a byte slice.
func Base64Decode(data []byte) ([]byte, error) {
	if data == nil {
		return nil, nil
	}
	decoded := make([]byte, base64.StdEncoding.DecodedLen(len(data)))
	n, err := base64.StdEncoding.Decode(decoded, data)
	if err != nil {
		return nil, fmt.Errorf("base64 decode failed: %w", err)
	}
	return decoded[:n], nil
}

var hexString = hex.EncodeToString

func sigSize() int {
	sigData := &SignatureData{
		PublicKey: make([]byte, ed25519.PublicKeySize),
		Signature: make([]byte, 64),
		ELFHash:   make([]byte, sha256.Size),
	}
	for i := 0; i < len(sigData.PublicKey); i++ {
		sigData.PublicKey[i] = byte(i)
	}
	for i := 0; i < len(sigData.Signature); i++ {
		sigData.Signature[i] = byte(i)
	}
	for i := 0; i < len(sigData.ELFHash); i++ {
		sigData.ELFHash[i] = byte(i)
	}
	v, _ := cborEncoder.Marshal(sigData)
	return len(v)
}
