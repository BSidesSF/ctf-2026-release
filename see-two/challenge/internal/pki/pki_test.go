package pki

import (
	"crypto/x509"
	"encoding/pem"
	"os"
	"path/filepath"
	"testing"
)

func TestEnsureCertificatesIncludesHostedServerSANs(t *testing.T) {
	certDir := t.TempDir()

	if err := EnsureCertificates(certDir); err != nil {
		t.Fatalf("EnsureCertificates returned error: %v", err)
	}

	certPEM, err := os.ReadFile(filepath.Join(certDir, serverCertName))
	if err != nil {
		t.Fatalf("ReadFile(server cert) returned error: %v", err)
	}
	block, _ := pem.Decode(certPEM)
	if block == nil {
		t.Fatal("Decode(server cert PEM) returned nil")
	}
	cert, err := x509.ParseCertificate(block.Bytes)
	if err != nil {
		t.Fatalf("ParseCertificate returned error: %v", err)
	}

	dnsNames := make(map[string]struct{}, len(cert.DNSNames))
	for _, name := range cert.DNSNames {
		dnsNames[name] = struct{}{}
	}
	for _, requiredName := range requiredServerDNSNames {
		if _, ok := dnsNames[requiredName]; !ok {
			t.Fatalf("server cert missing DNS SAN %q", requiredName)
		}
	}

	ipNames := make(map[string]struct{}, len(cert.IPAddresses))
	for _, ip := range cert.IPAddresses {
		ipNames[ip.String()] = struct{}{}
	}
	for _, requiredIP := range requiredServerIPs {
		if _, ok := ipNames[requiredIP.String()]; !ok {
			t.Fatalf("server cert missing IP SAN %q", requiredIP.String())
		}
	}
}

func TestEnsureServerCertificatesUsesExistingServerBundle(t *testing.T) {
	certDir := t.TempDir()

	for _, name := range []string{caCertName, serverCertName, serverKeyName} {
		src := filepath.Join("..", "..", "certs", name)
		dst := filepath.Join(certDir, name)
		data, err := os.ReadFile(src)
		if err != nil {
			t.Fatalf("ReadFile(%s) returned error: %v", src, err)
		}
		mode := os.FileMode(0o644)
		if name == serverKeyName {
			mode = 0o600
		}
		if err := os.WriteFile(dst, data, mode); err != nil {
			t.Fatalf("WriteFile(%s) returned error: %v", dst, err)
		}
	}

	if err := EnsureServerCertificates(certDir); err != nil {
		t.Fatalf("EnsureServerCertificates returned error: %v", err)
	}

	ok, err := serverCertHasRequiredSANs(filepath.Join(certDir, serverCertName))
	if err != nil {
		t.Fatalf("serverCertHasRequiredSANs returned error: %v", err)
	}
	if !ok {
		t.Fatal("server bundle should satisfy required SANs")
	}
}

func TestLoadClientTLSConfigFromPEM(t *testing.T) {
	caCertPEM, err := os.ReadFile(filepath.Join("..", "..", "certs", caCertName))
	if err != nil {
		t.Fatalf("ReadFile(ca cert) returned error: %v", err)
	}
	clientCertPEM, err := os.ReadFile(filepath.Join("..", "..", "certs", clientCertName))
	if err != nil {
		t.Fatalf("ReadFile(client cert) returned error: %v", err)
	}
	clientKeyPEM, err := os.ReadFile(filepath.Join("..", "..", "certs", clientKeyName))
	if err != nil {
		t.Fatalf("ReadFile(client key) returned error: %v", err)
	}

	cfg, err := LoadClientTLSConfigFromPEM(caCertPEM, clientCertPEM, clientKeyPEM, "see-two-f2136f52.challenges.bsidessf.net")
	if err != nil {
		t.Fatalf("LoadClientTLSConfigFromPEM returned error: %v", err)
	}
	if cfg.ServerName != "see-two-f2136f52.challenges.bsidessf.net" {
		t.Fatalf("cfg.ServerName = %q, want hosted name", cfg.ServerName)
	}
	if len(cfg.Certificates) != 1 {
		t.Fatalf("len(cfg.Certificates) = %d, want 1", len(cfg.Certificates))
	}
	if cfg.RootCAs == nil {
		t.Fatal("cfg.RootCAs is nil")
	}
}
