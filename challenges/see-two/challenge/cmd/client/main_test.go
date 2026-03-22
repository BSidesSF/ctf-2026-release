package main

import "testing"

func TestResolveBuiltServerAddr(t *testing.T) {
	original := builtServerAddr
	defer func() {
		builtServerAddr = original
	}()

	builtServerAddr = "10.0.0.8:9443"

	addr, err := resolveBuiltServerAddr()
	if err != nil {
		t.Fatalf("resolveBuiltServerAddr returned error: %v", err)
	}
	if addr != "10.0.0.8:9443" {
		t.Fatalf("resolveBuiltServerAddr = %q, want %q", addr, "10.0.0.8:9443")
	}
}

func TestResolveBuiltServerAddrRejectsEmpty(t *testing.T) {
	original := builtServerAddr
	defer func() {
		builtServerAddr = original
	}()

	builtServerAddr = "   "

	if _, err := resolveBuiltServerAddr(); err == nil {
		t.Fatal("resolveBuiltServerAddr succeeded for empty address")
	}
}

func TestResolveBuiltServerAddrRejectsMissingPort(t *testing.T) {
	original := builtServerAddr
	defer func() {
		builtServerAddr = original
	}()

	builtServerAddr = "10.0.0.8"

	if _, err := resolveBuiltServerAddr(); err == nil {
		t.Fatal("resolveBuiltServerAddr succeeded for address without port")
	}
}

func TestLoadClientTLSConfigUsesEmbeddedBundleByDefault(t *testing.T) {
	cfg, err := loadClientTLSConfig("", "see-two-f2136f52.challenges.bsidessf.net")
	if err != nil {
		t.Fatalf("loadClientTLSConfig returned error: %v", err)
	}
	if cfg.ServerName != "see-two-f2136f52.challenges.bsidessf.net" {
		t.Fatalf("cfg.ServerName = %q, want hosted name", cfg.ServerName)
	}
	if len(cfg.Certificates) != 1 {
		t.Fatalf("len(cfg.Certificates) = %d, want 1", len(cfg.Certificates))
	}
}
