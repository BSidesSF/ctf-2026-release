package main

import _ "embed"

// embedded certs mirror challenge/certs so built clients can authenticate
// without requiring a runtime cert directory.

//go:embed embedded-certs/ca-cert.pem
var embeddedCACertPEM []byte

//go:embed embedded-certs/client-cert.pem
var embeddedClientCertPEM []byte

//go:embed embedded-certs/client-key.pem
var embeddedClientKeyPEM []byte
