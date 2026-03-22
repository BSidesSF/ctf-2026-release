package main

import (
	"bufio"
	"crypto/aes"
	"crypto/cipher"
	cryptor "crypto/rand"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"errors"
	"flag"
	"fmt"
	"io"
	"math/big"
	"os"
	"path"
	"strings"
	"syscall"
	"time"
)

const prog_name = "kproof"
const debug_mode = false

const help_text = `
Commands:
    help          // Print this help
    help about    // Describe kproof purpose and usage
    help details  // Show submit-k protocol details
    help GM       // Explain Goldwasser-Micali encryption
    pubkey        // Print public key parameters n, e, x
    submit-k      // Submit knowledge commitment data
    validate-k    // Validate a kproof commitment certificate
    check-k       // Alias for validate-k
    exit          // Exit kproof
`

const help_about_text = `
kproof is a commitment tool for proving when knowledge was submitted.

Workflow:
 - You submit encrypted data that contains your knowledge.
 - The service decrypts it, hashes the plaintext with SHA-256, and issues a
   signed commitment certificate containing that hash and a timestamp.
 - You can keep the actual knowledge private until a later date.
 - Later, you reveal the knowledge and anyone can SHA-256 it and compare the
   result to the hash in the certificate.
 - If the hashes match and the certificate signature validates, it proves the
   revealed knowledge matches what was committed at the earlier time.

kproof lets you keep your knowledge secret using an AES key of your choice,
and you can transmit that key securely using GM (see help GM for details).
`

const help_details_text = `
submit-k protocol details:

1) Knowledge description:
   - First prompt in submit-k.
   - Allowed chars: [a-zA-Z0-9 _.-]
   - Max length: 64 chars.

2) Encrypted AES key (GM):
   - Send exactly 128 lines.
   - Each line is one GM ciphertext bit as hex with 0x prefix.
   - Use public n and x from "pubkey".
   - Let plaintext AES key be 128 bits, sent MSB first.
   - For each bit b:
       choose random y with 1 < y < n and gcd(y, n) = 1
       if b == 0: c = y^2 mod n
       if b == 1: c = x * y^2 mod n
       send c as "0x..."

3) IV:
   - One 128-bit hex string (32 hex chars, optional 0x prefix).

4) Length:
   - Decimal plaintext byte length.
   - Must be <= 1048576.

5) File payload:
   - Encrypt plaintext with AES-128-CBC using your chosen key + IV.
   - Null-pad the final block to 16 bytes if needed.
   - If plaintext is already 16-byte aligned, do not add extra padding.
   - Base64-encode ciphertext and send it (single or multiple lines).
   - End file input with a blank line.

Input order required by submit-k:
   submit-k
   <knowledge description>
   <128 GM key lines>
   <iv hex>
   <decimal plaintext length>
   <base64 ciphertext lines>
   <blank line>
`

const help_gm_text = `
Goldwasser-Micali (GM) encryption overview:

Key material used by this service:
 - Public: n, x
 - Private: p, q (with n = p*q)
 - p and q are odd primes.
 - x is chosen so x is a quadratic non-residue modulo both p and q.
   (Equivalent here to Jacobi(x,p) = -1 and Jacobi(x,q) = -1.)

How to encrypt one bit b:
  1) Choose random y with:
       1 < y < n
       gcd(y, n) = 1
  2) Compute r = y^2 mod n
  3) Output ciphertext:
       if b = 0: c = r mod n
       if b = 1: c = (x * r) mod n

Why this works:
 - Squares modulo n are encryptions of 0.
 - x times a square is an encryption of 1.
 - Fresh random y each time gives semantic security.

How to decrypt one bit (needs private p,q):
  1) Compute lp = Jacobi(c, p), lq = Jacobi(c, q)
  2) If lp = lq = 1, plaintext bit is 0
  3) If lp = lq = -1, plaintext bit is 1
  4) Any other result is invalid ciphertext for this setup

How submit-k uses GM:
 - AES key is 128 bits.
 - Encrypt each bit independently (MSB first) to produce 128 GM ciphertexts.
 - Send each ciphertext as one line: 0x<hex>
`

const begin_sig_marker = "-----BEGIN KPROOF COMMITMENT CERTIFICATE-----"
const end_sig_marker = "-----END KPROOF COMMITMENT CERTIFICATE-----"

type public_key struct {
	n *big.Int
	e *big.Int
	x *big.Int
}

type private_key struct {
	p *big.Int
	q *big.Int
	d *big.Int
}

type full_key struct {
	pub  public_key
	priv private_key
}

func main() {
	startup()

	if err := validate_long_flags(os.Args[1:]); err != nil {
		fmt.Fprintf(os.Stderr, "Error: %s\n", err)
		os.Exit(1)
	}

	gen_key_path := flag.String("gen-key", "", "generate a new keypair at <file> and <file>.pub")
	key_path := flag.String("key", "", "read keypair from <file> and <file>.pub")
	flag.Usage = func() {
		fmt.Fprintf(os.Stderr, "Usage: %s [--gen-key <file> | --key <file>]\n", prog_name)
	}
	flag.Parse()

	if *gen_key_path != "" && *key_path != "" {
		fmt.Fprintln(os.Stderr, "Error: use either --gen-key <file> or --key <file>, not both")
		os.Exit(1)
	}

	var key *full_key
	var err error
	switch {
	case *gen_key_path != "":
		_, err = generate_and_save_key(*gen_key_path)
		if err != nil {
			fmt.Fprintf(os.Stderr, "Error generating key: %s\n", err)
			os.Exit(1)
		}
		fmt.Fprintf(os.Stdout, "Generated keypair at %s and %s.pub\n", *gen_key_path, *gen_key_path)
		return
	case *key_path != "":
		key, err = load_full_key(*key_path)
		if err != nil {
			fmt.Fprintf(os.Stderr, "Error loading key: %s\n", err)
			os.Exit(1)
		}
		if debug_mode {
			fmt.Fprintf(os.Stdout, "Loaded keypair from %s and %s.pub\n", *key_path, *key_path)
		}
	default:
		fmt.Fprintln(os.Stderr, "Error: --key <file> is required when --gen-key is not used")
		flag.Usage()
		os.Exit(1)
	}

	repl(key, debug_mode)
}

func startup() {
	change_bin_dir()
	limit_time(5)

	banner_buf, err := read_file_ro("./banner.txt")
	if err != nil {
		fmt.Fprintf(os.Stderr, "Unable to read banner: %s\n", err)
		os.Exit(1)
	}
	fmt.Fprint(os.Stdout, string(banner_buf))
	fmt.Fprintln(os.Stdout, "Welcome to KProof, a secure proof-of-knowledge commitment tool!")
}

func repl(key *full_key, debug bool) {
	input := bufio.NewScanner(os.Stdin)
	scan_buffer := make([]byte, 65536)
	input.Buffer(scan_buffer, 3*1024*1024)

	fmt.Fprintln(os.Stdout, "Type \"help\" for a list of commands.")

	for {
		fmt.Fprintf(os.Stdout, "\n%s> ", prog_name)
		if !input.Scan() {
			fmt.Fprintln(os.Stdout, "")
			return
		}

		text := strings.TrimSpace(input.Text())
		if text == "" {
			continue
		}

		tokens := strings.Split(text, " ")
		switch tokens[0] {
		case "help", "h", "?":
			if len(tokens) > 1 {
				switch strings.ToLower(tokens[1]) {
				case "about":
					fmt.Fprintf(os.Stdout, "%s", help_about_text)
				case "details":
					fmt.Fprintf(os.Stdout, "%s", help_details_text)
				case "gm":
					fmt.Fprintf(os.Stdout, "%s", help_gm_text)
				default:
					print_help()
				}
			} else {
				print_help()
			}
		case "pubkey":
			fmt.Fprintf(os.Stdout, "n: 0x%s\n", key.pub.n.Text(16))
			fmt.Fprintf(os.Stdout, "e: 0x%s\n", key.pub.e.Text(16))
			fmt.Fprintf(os.Stdout, "x: 0x%s\n", key.pub.x.Text(16))
		case "submit-k":
			if err := handle_submit_k(input, key, debug); err != nil {
				fmt.Fprintf(os.Stdout, "submit-k error: %s\n", err)
			}
		case "validate-k", "check-k":
			if err := handle_validate_key(input, key); err != nil {
				fmt.Fprintf(os.Stdout, "validate-k error: %s\n", err)
			}
		case "exit", "quit":
			return
		default:
			fmt.Fprintf(os.Stdout, "%s: `%s` command not found. Try \"help\".\n", prog_name, tokens[0])
		}
	}
}

func print_help() {
	fmt.Fprintf(os.Stdout, "\n%s help:\n%s", prog_name, help_text)
}

func generate_and_save_key(base_path string) (*full_key, error) {
	key, err := generate_full_key(2048)
	if err != nil {
		return nil, err
	}
	if err := write_key_files(base_path, key); err != nil {
		return nil, err
	}
	return key, nil
}

func generate_full_key(bits int) (*full_key, error) {
	if bits < 1024 || bits%2 != 0 {
		return nil, errors.New("key size must be even and at least 1024 bits")
	}

	e := big.NewInt(65537)
	prime_bits := bits / 2

	var p *big.Int
	var q *big.Int
	var d *big.Int

	for {
		var err error
		p, err = cryptor.Prime(cryptor.Reader, prime_bits)
		if err != nil {
			return nil, err
		}
		q, err = cryptor.Prime(cryptor.Reader, prime_bits)
		if err != nil {
			return nil, err
		}
		if p.Cmp(q) == 0 {
			continue
		}

		pm1 := new(big.Int).Sub(p, big.NewInt(1))
		qm1 := new(big.Int).Sub(q, big.NewInt(1))
		g := new(big.Int).GCD(nil, nil, pm1, qm1)
		lambda := new(big.Int).Div(new(big.Int).Mul(pm1, qm1), g)

		d = new(big.Int).ModInverse(e, lambda)
		if d != nil {
			break
		}
	}

	n := new(big.Int).Mul(p, q)
	x, err := generate_gmx(p, q, n)
	if err != nil {
		return nil, err
	}

	return &full_key{
		pub: public_key{
			n: n,
			e: e,
			x: x,
		},
		priv: private_key{
			p: p,
			q: q,
			d: d,
		},
	}, nil
}

func generate_gmx(p *big.Int, q *big.Int, n *big.Int) (*big.Int, error) {
	one := big.NewInt(1)
	for {
		x, err := cryptor.Int(cryptor.Reader, n)
		if err != nil {
			return nil, err
		}
		if x.Cmp(one) <= 0 {
			continue
		}
		if new(big.Int).GCD(nil, nil, x, n).Cmp(one) != 0 {
			continue
		}
		if big.Jacobi(x, p) == -1 && big.Jacobi(x, q) == -1 {
			return x, nil
		}
	}
}

func write_key_files(base_path string, key *full_key) error {
	priv_text := strings.Join([]string{
		fmt.Sprintf("p=%s", key.priv.p.Text(16)),
		fmt.Sprintf("q=%s", key.priv.q.Text(16)),
		fmt.Sprintf("d=%s", key.priv.d.Text(16)),
		"",
	}, "\n")
	pub_text := strings.Join([]string{
		fmt.Sprintf("n=%s", key.pub.n.Text(16)),
		fmt.Sprintf("e=%s", key.pub.e.Text(16)),
		fmt.Sprintf("x=%s", key.pub.x.Text(16)),
		"",
	}, "\n")

	if err := os.WriteFile(base_path, []byte(priv_text), 0600); err != nil {
		return err
	}
	if err := os.WriteFile(base_path+".pub", []byte(pub_text), 0644); err != nil {
		return err
	}
	return nil
}

func load_full_key(base_path string) (*full_key, error) {
	priv_fields, err := read_key_file(base_path)
	if err != nil {
		return nil, err
	}
	pub_fields, err := read_key_file(base_path + ".pub")
	if err != nil {
		return nil, err
	}

	p, err := field_to_big_int(priv_fields, "p")
	if err != nil {
		return nil, err
	}
	q, err := field_to_big_int(priv_fields, "q")
	if err != nil {
		return nil, err
	}
	d, err := field_to_big_int(priv_fields, "d")
	if err != nil {
		return nil, err
	}
	n, err := field_to_big_int(pub_fields, "n")
	if err != nil {
		return nil, err
	}
	e, err := field_to_big_int(pub_fields, "e")
	if err != nil {
		return nil, err
	}
	x, err := field_to_big_int(pub_fields, "x")
	if err != nil {
		return nil, err
	}

	if new(big.Int).Mul(p, q).Cmp(n) != 0 {
		return nil, errors.New("key mismatch: n != p*q")
	}

	return &full_key{
		pub: public_key{
			n: n,
			e: e,
			x: x,
		},
		priv: private_key{
			p: p,
			q: q,
			d: d,
		},
	}, nil
}

func read_key_file(file_path string) (map[string]string, error) {
	raw, err := read_file_ro(file_path)
	if err != nil {
		return nil, err
	}

	out := make(map[string]string)
	lines := strings.Split(string(raw), "\n")
	for _, line := range lines {
		line = strings.TrimSpace(line)
		if line == "" || strings.HasPrefix(line, "#") {
			continue
		}
		parts := strings.SplitN(line, "=", 2)
		if len(parts) != 2 {
			return nil, fmt.Errorf("invalid line in %s: %q", file_path, line)
		}
		out[strings.TrimSpace(parts[0])] = strings.TrimSpace(parts[1])
	}
	return out, nil
}

func field_to_big_int(fields map[string]string, name string) (*big.Int, error) {
	value, ok := fields[name]
	if !ok || value == "" {
		return nil, fmt.Errorf("missing field %q", name)
	}
	parsed, ok := new(big.Int).SetString(value, 16)
	if !ok || parsed == nil {
		return nil, fmt.Errorf("invalid hex value for %q", name)
	}
	return parsed, nil
}

func change_bin_dir() {
	dest, err := os.Readlink("/proc/self/exe")
	if err != nil {
		fmt.Fprintf(os.Stderr, "Error reading link: %s\n", err)
		return
	}
	if err := os.Chdir(path.Dir(dest)); err != nil {
		fmt.Fprintf(os.Stderr, "Error changing directory: %s\n", err)
	}
}

func limit_time(secs int) {
	lims := &syscall.Rlimit{
		Cur: uint64(secs),
		Max: uint64(secs),
	}
	if err := syscall.Setrlimit(syscall.RLIMIT_CPU, lims); err != nil {
		if inner_err := syscall.Getrlimit(syscall.RLIMIT_CPU, lims); inner_err != nil {
			fmt.Fprintf(os.Stderr, "Error getting limits: %s\n", inner_err)
		} else if lims.Cur > 0 {
			return
		}
		fmt.Fprintf(os.Stderr, "Error setting limits: %s\n", err)
		os.Exit(1)
	}
}

func validate_long_flags(args []string) error {
	for _, arg := range args {
		if strings.HasPrefix(arg, "--") || !strings.HasPrefix(arg, "-") {
			continue
		}
		return fmt.Errorf("invalid option %q (use --long-option form)", arg)
	}
	return nil
}

func handle_submit_k(input *bufio.Scanner, key *full_key, debug bool) error {
	const gm_key_lines = 128
	const max_data_len = 1 << 20
	const max_b64_len = 2 << 20

	fmt.Fprintf(os.Stdout, "Knowledge description (1-64 chars [a-zA-Z0-9 _.-])> ")
	if !input.Scan() {
		return errors.New("unexpected EOF while reading knowledge description")
	}
	knowledge_desc := input.Text()
	if !valid_knowledge_desc(knowledge_desc) {
		return errors.New("invalid description: must match [a-zA-Z0-9 _.-] and be 1-64 chars")
	}

	enc_key := make([]*big.Int, 0, gm_key_lines)
	fmt.Fprintf(os.Stdout, "Encrypted key (128 lines, each 0x... hex):\n")
	fmt.Fprintf(os.Stdout, "key> ")
	for i := 0; i < gm_key_lines; i++ {
		if !input.Scan() {
			return errors.New("unexpected EOF while reading encrypted key")
		}
		line := strings.TrimSpace(input.Text())
		if !strings.HasPrefix(line, "0x") || len(line) <= 2 {
			return fmt.Errorf("invalid key line %d: expected 0x... hex", i)
		}
		k, ok := new(big.Int).SetString(line[2:], 16)
		if !ok || k == nil {
			return fmt.Errorf("invalid key line %d: expected hex integer", i)
		}
		enc_key = append(enc_key, k)
	}
	dec_key, err := decrypt_gm_key_bits(enc_key, key.priv.p, key.priv.q)
	if err != nil {
		return fmt.Errorf("unable to decrypt GM key: %w", err)
	}
	if debug {
		fmt.Fprintf(os.Stdout, "debug decrypted aes key: 0x%s\n", hex.EncodeToString(dec_key))
	}

	fmt.Fprintf(os.Stdout, "IV (128-bit hex string)> ")
	if !input.Scan() {
		return errors.New("unexpected EOF while reading IV")
	}
	iv_text := strings.TrimSpace(input.Text())
	if strings.HasPrefix(iv_text, "0x") {
		iv_text = iv_text[2:]
	}
	if len(iv_text) != 32 {
		return errors.New("IV must be exactly 128 bits (32 hex chars)")
	}
	iv, err := hex.DecodeString(iv_text)
	if err != nil {
		return errors.New("IV must be valid hex")
	}

	fmt.Fprintf(os.Stdout, "Length (decimal, max 1048576)> ")
	if !input.Scan() {
		return errors.New("unexpected EOF while reading length")
	}
	length_text := strings.TrimSpace(input.Text())
	length, ok := new(big.Int).SetString(length_text, 10)
	if !ok || length == nil || length.Sign() < 0 {
		return errors.New("length must be a non-negative decimal integer")
	}
	if length.Cmp(big.NewInt(max_data_len)) > 0 {
		return errors.New("length exceeds 1MB limit")
	}
	declared_len := int(length.Int64())

	fmt.Fprintf(os.Stdout, "File (base64; end with blank line)> \n")
	var base64_builder strings.Builder
	for {
		if !input.Scan() {
			return errors.New("unexpected EOF while reading file data")
		}
		line := input.Text()
		if strings.TrimSpace(line) == "" {
			break
		}
		if base64_builder.Len()+len(line) > max_b64_len {
			drain_until_blank(input)
			return errors.New("base64 input exceeds 2MB limit")
		}
		base64_builder.WriteString(strings.TrimSpace(line))
	}

	decoded, err := base64.StdEncoding.DecodeString(base64_builder.String())
	if err != nil {
		return fmt.Errorf("invalid base64 file data: %w", err)
	}
	if len(decoded)%aes.BlockSize != 0 {
		return errors.New("ciphertext length must be a multiple of 16 bytes")
	}
	if len(decoded) < declared_len {
		return fmt.Errorf("ciphertext too short: declared length %d bytes, ciphertext %d bytes", declared_len, len(decoded))
	}
	expected_cipher_len := ((declared_len + (aes.BlockSize - 1)) / aes.BlockSize) * aes.BlockSize
	if len(decoded) != expected_cipher_len {
		return fmt.Errorf(
			"ciphertext length mismatch: expected %d bytes for declared length %d, got %d",
			expected_cipher_len,
			declared_len,
			len(decoded),
		)
	}
	if len(decoded) > max_data_len+aes.BlockSize {
		return errors.New("decoded ciphertext exceeds maximum size")
	}

	plaintext_padded, err := aes_cbc_decrypt(decoded, dec_key, iv)
	if err != nil {
		return err
	}
	plaintext := plaintext_padded[:declared_len]

	file_hash := sha256.Sum256(plaintext)
	if debug {
		fmt.Fprintf(os.Stdout, "debug sha256 plaintext: %x\n", file_hash)
	}

	statement_date := time.Now().UTC().Format("2006-01-02 15:04:05 UTC")
	statement_unwrapped := fmt.Sprintf(
		"On %s proof of knowledge %s, with hash %x was presented.",
		statement_date,
		knowledge_desc,
		file_hash,
	)
	statement := wrap_text_width(statement_unwrapped, 79)
	statement_hash := sha256.Sum256([]byte(statement))

	signature_b64, err := rsa_sign_hash_base64(statement_hash[:], key.priv.d, key.pub.n)
	if err != nil {
		return fmt.Errorf("unable to generate signature: %w", err)
	}

	fmt.Fprintf(os.Stdout, "submit-k accepted: %d bytes\n", len(plaintext))
	fmt.Fprintln(os.Stdout, begin_sig_marker)
	fmt.Fprintln(os.Stdout, "")
	fmt.Fprintln(os.Stdout, statement)
	fmt.Fprintf(os.Stdout, "\nSigned SHA256: %x\n", statement_hash)
	fmt.Fprintln(os.Stdout, "RSA Signature:")
	for _, line := range wrap_fixed_width(signature_b64, 72) {
		fmt.Fprintln(os.Stdout, line)
	}
	fmt.Fprintln(os.Stdout, end_sig_marker)
	return nil
}

func drain_until_blank(input *bufio.Scanner) {
	for input.Scan() {
		if strings.TrimSpace(input.Text()) == "" {
			return
		}
	}
}

func decrypt_gm_key_bits(enc_key []*big.Int, p *big.Int, q *big.Int) ([]byte, error) {
	if len(enc_key) != 128 {
		return nil, fmt.Errorf("expected 128 GM key bits, got %d", len(enc_key))
	}

	key_bytes := make([]byte, 16)
	for i, c := range enc_key {
		lp := big.Jacobi(c, p)
		lq := big.Jacobi(c, q)
		if lp == 0 || lq == 0 {
			return nil, fmt.Errorf("ciphertext at bit %d is not invertible modulo p or q", i)
		}
		if lp != lq {
			return nil, fmt.Errorf("ciphertext at bit %d has inconsistent residuosity", i)
		}
		bit := 0
		if lp == -1 {
			bit = 1
		}
		if bit == 1 {
			key_bytes[i/8] |= 1 << uint(7-(i%8))
		}
	}
	return key_bytes, nil
}

func aes_cbc_decrypt(ciphertext []byte, key []byte, iv []byte) ([]byte, error) {
	if len(key) != 16 {
		return nil, errors.New("AES key must be 16 bytes")
	}
	if len(iv) != aes.BlockSize {
		return nil, errors.New("IV must be 16 bytes")
	}
	if len(ciphertext)%aes.BlockSize != 0 {
		return nil, errors.New("ciphertext length must be a multiple of AES block size")
	}
	block, err := aes.NewCipher(key)
	if err != nil {
		return nil, fmt.Errorf("unable to initialize AES: %w", err)
	}
	plaintext := make([]byte, len(ciphertext))
	mode := cipher.NewCBCDecrypter(block, iv)
	mode.CryptBlocks(plaintext, ciphertext)
	return plaintext, nil
}

func rsa_sign_hash_base64(hash []byte, d *big.Int, n *big.Int) (string, error) {
	// PKCS#1 v1.5 signature encoding for SHA-256.
	if len(hash) != sha256.Size {
		return "", fmt.Errorf("expected %d-byte SHA-256 hash, got %d", sha256.Size, len(hash))
	}
	t := make([]byte, 0, len(sha256_digest_info_prefix)+len(hash))
	t = append(t, sha256_digest_info_prefix...)
	t = append(t, hash...)

	mod_bytes := (n.BitLen() + 7) / 8
	if mod_bytes < len(t)+11 {
		return "", errors.New("RSA modulus too small for PKCS#1 v1.5 signature")
	}
	ps_len := mod_bytes - len(t) - 3
	em := make([]byte, 0, mod_bytes)
	em = append(em, 0x00, 0x01)
	for i := 0; i < ps_len; i++ {
		em = append(em, 0xff)
	}
	em = append(em, 0x00)
	em = append(em, t...)

	msg := new(big.Int).SetBytes(em)
	sig_int := new(big.Int).Exp(msg, d, n)
	sig_bytes := sig_int.FillBytes(make([]byte, mod_bytes))
	return base64.StdEncoding.EncodeToString(sig_bytes), nil
}

func wrap_fixed_width(input string, width int) []string {
	if width <= 0 {
		return []string{input}
	}
	lines := make([]string, 0, (len(input)+width-1)/width)
	for len(input) > width {
		lines = append(lines, input[:width])
		input = input[width:]
	}
	if len(input) > 0 {
		lines = append(lines, input)
	}
	return lines
}

func wrap_text_width(input string, width int) string {
	if width <= 0 || len(input) <= width {
		return input
	}
	lines := make([]string, 0, (len(input)+width-1)/width)
	rest := input
	for len(rest) > width {
		cut := strings.LastIndex(rest[:width+1], " ")
		if cut <= 0 {
			cut = width
			lines = append(lines, rest[:cut])
			rest = rest[cut:]
			continue
		}
		lines = append(lines, rest[:cut])
		rest = rest[cut+1:]
	}
	if len(rest) > 0 {
		lines = append(lines, rest)
	}
	return strings.Join(lines, "\n")
}

var sha256_digest_info_prefix = []byte{
	0x30, 0x31, 0x30, 0x0d, 0x06, 0x09,
	0x60, 0x86, 0x48, 0x01, 0x65, 0x03,
	0x04, 0x02, 0x01, 0x05, 0x00, 0x04, 0x20,
}

func handle_validate_key(input *bufio.Scanner, key *full_key) error {
	fmt.Fprintf(os.Stdout, "Paste certificate block (end at %s):\n", end_sig_marker)

	lines := make([]string, 0, 64)
	seen_begin := false
	for {
		if !input.Scan() {
			return errors.New("unexpected EOF while reading certificate block")
		}
		line := input.Text()
		if !seen_begin {
			if strings.TrimSpace(line) == begin_sig_marker {
				seen_begin = true
				lines = append(lines, begin_sig_marker)
			}
			continue
		}
		lines = append(lines, line)
		if strings.TrimSpace(line) == end_sig_marker {
			break
		}
	}
	if len(lines) < 2 || strings.TrimSpace(lines[0]) != begin_sig_marker {
		return errors.New("missing begin certificate marker")
	}
	if strings.TrimSpace(lines[len(lines)-1]) != end_sig_marker {
		return errors.New("missing end certificate marker")
	}

	body := lines[1 : len(lines)-1]
	signed_idx := -1
	for i, line := range body {
		if strings.HasPrefix(line, "Signed SHA256:") {
			signed_idx = i
			break
		}
	}
	if signed_idx == -1 {
		return errors.New("missing Signed SHA256 line")
	}
	if signed_idx+1 >= len(body) || strings.TrimSpace(body[signed_idx+1]) != "RSA Signature:" {
		return errors.New("missing RSA Signature section")
	}

	statement_lines := body[:signed_idx]
	for len(statement_lines) > 0 && strings.TrimSpace(statement_lines[0]) == "" {
		statement_lines = statement_lines[1:]
	}
	for len(statement_lines) > 0 && strings.TrimSpace(statement_lines[len(statement_lines)-1]) == "" {
		statement_lines = statement_lines[:len(statement_lines)-1]
	}
	if len(statement_lines) == 0 {
		return errors.New("missing statement text")
	}
	trimmed_statement_lines := make([]string, 0, len(statement_lines))
	for _, line := range statement_lines {
		trimmed_statement_lines = append(trimmed_statement_lines, strings.TrimSpace(line))
	}
	statement_flat := strings.Join(trimmed_statement_lines, " ")
	statement := wrap_text_width(statement_flat, 79)

	included_hash_hex := strings.TrimSpace(strings.TrimPrefix(body[signed_idx], "Signed SHA256:"))
	included_hash, err := hex.DecodeString(included_hash_hex)
	if err != nil || len(included_hash) != sha256.Size {
		return errors.New("invalid Signed SHA256 value")
	}
	statement_hash := sha256.Sum256([]byte(statement))
	if !equal_bytes(included_hash, statement_hash[:]) {
		fmt.Fprintln(os.Stdout, "Signature incorrect, likely forged!")
		return nil
	}

	sig_lines := body[signed_idx+2:]
	for len(sig_lines) > 0 && strings.TrimSpace(sig_lines[0]) == "" {
		sig_lines = sig_lines[1:]
	}
	for len(sig_lines) > 0 && strings.TrimSpace(sig_lines[len(sig_lines)-1]) == "" {
		sig_lines = sig_lines[:len(sig_lines)-1]
	}
	if len(sig_lines) == 0 {
		return errors.New("missing RSA signature data")
	}
	var sig_b64 strings.Builder
	for _, line := range sig_lines {
		sig_b64.WriteString(strings.TrimSpace(line))
	}
	sig, err := base64.StdEncoding.DecodeString(sig_b64.String())
	if err != nil {
		return errors.New("invalid RSA signature base64")
	}

	ok := rsa_verify_pkcs1_v15_sha256(sig, statement_hash[:], key.pub.e, key.pub.n)
	if ok {
		fmt.Fprintln(os.Stdout, "Signature validated!")
	} else {
		fmt.Fprintln(os.Stdout, "Signature incorrect, likely forged!")
	}
	return nil
}

func rsa_verify_pkcs1_v15_sha256(sig []byte, hash []byte, e *big.Int, n *big.Int) bool {
	if len(hash) != sha256.Size {
		return false
	}
	mod_bytes := (n.BitLen() + 7) / 8
	if len(sig) > mod_bytes {
		return false
	}
	sig_int := new(big.Int).SetBytes(sig)
	if sig_int.Cmp(n) >= 0 {
		return false
	}
	em_int := new(big.Int).Exp(sig_int, e, n)
	em := em_int.FillBytes(make([]byte, mod_bytes))

	t := make([]byte, 0, len(sha256_digest_info_prefix)+len(hash))
	t = append(t, sha256_digest_info_prefix...)
	t = append(t, hash...)
	if len(em) < len(t)+11 {
		return false
	}
	if em[0] != 0x00 || em[1] != 0x01 {
		return false
	}
	i := 2
	for i < len(em) && em[i] == 0xff {
		i++
	}
	if i < 10 || i >= len(em) || em[i] != 0x00 {
		return false
	}
	i++
	if len(em)-i != len(t) {
		return false
	}
	return equal_bytes(em[i:], t)
}

func equal_bytes(a []byte, b []byte) bool {
	if len(a) != len(b) {
		return false
	}
	for i := range a {
		if a[i] != b[i] {
			return false
		}
	}
	return true
}

func valid_knowledge_desc(s string) bool {
	if len(s) == 0 || len(s) > 64 {
		return false
	}
	for i := 0; i < len(s); i++ {
		c := s[i]
		if (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == ' ' || c == '_' || c == '-' || c == '.' {
			continue
		}
		return false
	}
	return true
}

func read_file_ro(file_path string) ([]byte, error) {
	f, err := os.Open(file_path)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	return io.ReadAll(f)
}
