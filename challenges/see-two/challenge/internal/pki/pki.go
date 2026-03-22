package pki

import (
	"crypto/rand"
	"crypto/rsa"
	"crypto/tls"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/pem"
	"errors"
	"fmt"
	"math/big"
	"net"
	"os"
	"path/filepath"
	"time"
)

const (
	caCertName     = "ca-cert.pem"
	caKeyName      = "ca-key.pem"
	serverCertName = "server-cert.pem"
	serverKeyName  = "server-key.pem"
	clientCertName = "client-cert.pem"
	clientKeyName  = "client-key.pem"
)

var requiredServerDNSNames = []string{
	"localhost",
	"see-two-f2136f52.challenges.bsidessf.net",
}

var requiredServerIPs = []net.IP{
	net.ParseIP("127.0.0.1"),
	net.ParseIP("::1"),
}

func EnsureCertificates(certDir string) error {
	if certDir == "" {
		return errors.New("certificate directory is required")
	}

	if err := os.MkdirAll(certDir, 0o755); err != nil {
		return fmt.Errorf("create cert directory: %w", err)
	}

	required := []string{
		filepath.Join(certDir, caCertName),
		filepath.Join(certDir, caKeyName),
		filepath.Join(certDir, serverCertName),
		filepath.Join(certDir, serverKeyName),
		filepath.Join(certDir, clientCertName),
		filepath.Join(certDir, clientKeyName),
	}
	allExist := true
	for _, file := range required {
		if _, err := os.Stat(file); err != nil {
			allExist = false
			break
		}
	}
	if allExist {
		ok, err := serverCertHasRequiredSANs(filepath.Join(certDir, serverCertName))
		if err == nil && ok {
			return nil
		}
	}

	return generate(certDir)
}

func EnsureServerCertificates(certDir string) error {
	if certDir == "" {
		return errors.New("certificate directory is required")
	}
	if err := os.MkdirAll(certDir, 0o755); err != nil {
		return fmt.Errorf("create cert directory: %w", err)
	}

	required := []string{
		filepath.Join(certDir, caCertName),
		filepath.Join(certDir, serverCertName),
		filepath.Join(certDir, serverKeyName),
	}
	for _, file := range required {
		if _, err := os.Stat(file); err != nil {
			return EnsureCertificates(certDir)
		}
	}

	ok, err := serverCertHasRequiredSANs(filepath.Join(certDir, serverCertName))
	if err != nil || !ok {
		return EnsureCertificates(certDir)
	}
	return nil
}

func EnsureClientCertificates(certDir string) error {
	if certDir == "" {
		return errors.New("certificate directory is required")
	}
	if err := os.MkdirAll(certDir, 0o755); err != nil {
		return fmt.Errorf("create cert directory: %w", err)
	}

	required := []string{
		filepath.Join(certDir, caCertName),
		filepath.Join(certDir, clientCertName),
		filepath.Join(certDir, clientKeyName),
	}
	for _, file := range required {
		if _, err := os.Stat(file); err != nil {
			return EnsureCertificates(certDir)
		}
	}
	return nil
}

func serverCertHasRequiredSANs(certPath string) (bool, error) {
	certPEM, err := os.ReadFile(certPath)
	if err != nil {
		return false, fmt.Errorf("read server cert: %w", err)
	}
	block, _ := pem.Decode(certPEM)
	if block == nil {
		return false, errors.New("decode server cert PEM")
	}
	cert, err := x509.ParseCertificate(block.Bytes)
	if err != nil {
		return false, fmt.Errorf("parse server cert: %w", err)
	}

	dnsNames := make(map[string]struct{}, len(cert.DNSNames))
	for _, name := range cert.DNSNames {
		dnsNames[name] = struct{}{}
	}
	for _, requiredName := range requiredServerDNSNames {
		if _, ok := dnsNames[requiredName]; !ok {
			return false, nil
		}
	}

	ipNames := make(map[string]struct{}, len(cert.IPAddresses))
	for _, ip := range cert.IPAddresses {
		ipNames[ip.String()] = struct{}{}
	}
	for _, requiredIP := range requiredServerIPs {
		if _, ok := ipNames[requiredIP.String()]; !ok {
			return false, nil
		}
	}
	return true, nil
}

func LoadServerTLSConfig(certDir string) (*tls.Config, error) {
	serverPair, err := tls.LoadX509KeyPair(filepath.Join(certDir, serverCertName), filepath.Join(certDir, serverKeyName))
	if err != nil {
		return nil, fmt.Errorf("load server keypair: %w", err)
	}

	caCertPEM, err := os.ReadFile(filepath.Join(certDir, caCertName))
	if err != nil {
		return nil, fmt.Errorf("read ca cert: %w", err)
	}
	pool := x509.NewCertPool()
	if !pool.AppendCertsFromPEM(caCertPEM) {
		return nil, errors.New("append ca cert to pool")
	}

	return &tls.Config{
		Certificates: []tls.Certificate{serverPair},
		ClientAuth:   tls.RequireAndVerifyClientCert,
		ClientCAs:    pool,
		MinVersion:   tls.VersionTLS13,
	}, nil
}

func LoadClientTLSConfig(certDir, serverName string) (*tls.Config, error) {
	caCertPEM, err := os.ReadFile(filepath.Join(certDir, caCertName))
	if err != nil {
		return nil, fmt.Errorf("read ca cert: %w", err)
	}
	clientCertPEM, err := os.ReadFile(filepath.Join(certDir, clientCertName))
	if err != nil {
		return nil, fmt.Errorf("read client cert: %w", err)
	}
	clientKeyPEM, err := os.ReadFile(filepath.Join(certDir, clientKeyName))
	if err != nil {
		return nil, fmt.Errorf("read client key: %w", err)
	}
	return LoadClientTLSConfigFromPEM(caCertPEM, clientCertPEM, clientKeyPEM, serverName)
}

func LoadClientTLSConfigFromPEM(caCertPEM, clientCertPEM, clientKeyPEM []byte, serverName string) (*tls.Config, error) {
	if serverName == "" {
		serverName = "localhost"
	}

	clientPair, err := tls.X509KeyPair(clientCertPEM, clientKeyPEM)
	if err != nil {
		return nil, fmt.Errorf("load client keypair: %w", err)
	}
	pool := x509.NewCertPool()
	if !pool.AppendCertsFromPEM(caCertPEM) {
		return nil, errors.New("append ca cert to pool")
	}

	return &tls.Config{
		ServerName:   serverName,
		Certificates: []tls.Certificate{clientPair},
		RootCAs:      pool,
		MinVersion:   tls.VersionTLS13,
	}, nil
}

func generate(certDir string) error {
	now := time.Now().UTC()

	caKey, err := rsa.GenerateKey(rand.Reader, 4096)
	if err != nil {
		return fmt.Errorf("generate ca key: %w", err)
	}
	caTemplate := &x509.Certificate{
		SerialNumber:          serial(),
		Subject:               pkix.Name{CommonName: "see-two-ca"},
		NotBefore:             now.Add(-time.Hour),
		NotAfter:              now.AddDate(10, 0, 0),
		KeyUsage:              x509.KeyUsageCertSign | x509.KeyUsageCRLSign | x509.KeyUsageDigitalSignature,
		BasicConstraintsValid: true,
		IsCA:                  true,
		MaxPathLen:            1,
	}
	caDER, err := x509.CreateCertificate(rand.Reader, caTemplate, caTemplate, &caKey.PublicKey, caKey)
	if err != nil {
		return fmt.Errorf("create ca cert: %w", err)
	}

	if err := writeCert(filepath.Join(certDir, caCertName), caDER); err != nil {
		return err
	}
	if err := writeRSAKey(filepath.Join(certDir, caKeyName), caKey); err != nil {
		return err
	}

	serverKey, err := rsa.GenerateKey(rand.Reader, 4096)
	if err != nil {
		return fmt.Errorf("generate server key: %w", err)
	}
	serverTemplate := &x509.Certificate{
		SerialNumber: serial(),
		Subject:      pkix.Name{CommonName: "see-two-server"},
		NotBefore:    now.Add(-time.Hour),
		NotAfter:     now.AddDate(5, 0, 0),
		KeyUsage:     x509.KeyUsageDigitalSignature | x509.KeyUsageKeyEncipherment,
		ExtKeyUsage:  []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth},
		DNSNames:     append([]string(nil), requiredServerDNSNames...),
		IPAddresses:  append([]net.IP(nil), requiredServerIPs...),
	}
	serverDER, err := x509.CreateCertificate(rand.Reader, serverTemplate, caTemplate, &serverKey.PublicKey, caKey)
	if err != nil {
		return fmt.Errorf("create server cert: %w", err)
	}
	if err := writeCert(filepath.Join(certDir, serverCertName), serverDER); err != nil {
		return err
	}
	if err := writeRSAKey(filepath.Join(certDir, serverKeyName), serverKey); err != nil {
		return err
	}

	clientKey, err := rsa.GenerateKey(rand.Reader, 4096)
	if err != nil {
		return fmt.Errorf("generate client key: %w", err)
	}
	clientTemplate := &x509.Certificate{
		SerialNumber: serial(),
		Subject:      pkix.Name{CommonName: "see-two-client"},
		NotBefore:    now.Add(-time.Hour),
		NotAfter:     now.AddDate(5, 0, 0),
		KeyUsage:     x509.KeyUsageDigitalSignature | x509.KeyUsageKeyEncipherment,
		ExtKeyUsage:  []x509.ExtKeyUsage{x509.ExtKeyUsageClientAuth},
	}
	clientDER, err := x509.CreateCertificate(rand.Reader, clientTemplate, caTemplate, &clientKey.PublicKey, caKey)
	if err != nil {
		return fmt.Errorf("create client cert: %w", err)
	}
	if err := writeCert(filepath.Join(certDir, clientCertName), clientDER); err != nil {
		return err
	}
	if err := writeRSAKey(filepath.Join(certDir, clientKeyName), clientKey); err != nil {
		return err
	}

	return nil
}

func serial() *big.Int {
	sn, err := rand.Int(rand.Reader, new(big.Int).Lsh(big.NewInt(1), 128))
	if err != nil {
		return big.NewInt(time.Now().UnixNano())
	}
	return sn
}

func writeCert(path string, derBytes []byte) error {
	f, err := os.OpenFile(path, os.O_CREATE|os.O_TRUNC|os.O_WRONLY, 0o644)
	if err != nil {
		return fmt.Errorf("open cert file %s: %w", path, err)
	}
	defer f.Close()

	if err := pem.Encode(f, &pem.Block{Type: "CERTIFICATE", Bytes: derBytes}); err != nil {
		return fmt.Errorf("write cert file %s: %w", path, err)
	}
	return nil
}

func writeRSAKey(path string, key *rsa.PrivateKey) error {
	f, err := os.OpenFile(path, os.O_CREATE|os.O_TRUNC|os.O_WRONLY, 0o600)
	if err != nil {
		return fmt.Errorf("open key file %s: %w", path, err)
	}
	defer f.Close()

	if err := pem.Encode(f, &pem.Block{Type: "RSA PRIVATE KEY", Bytes: x509.MarshalPKCS1PrivateKey(key)}); err != nil {
		return fmt.Errorf("write key file %s: %w", path, err)
	}
	return nil
}
