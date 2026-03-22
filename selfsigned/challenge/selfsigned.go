package selfsigned

import (
	_ "embed"
	"fmt"
	"log/slog"
	"strings"

	"github.com/BSidesSF/ctf-2026/challenges/selfsigned/internal"
)

type Signer = internal.Signer
type ELFSigner = internal.ELFSigner
type ELFSignerOpt = internal.ELFSignerOpt
type ELFSignature = internal.SignatureData

var (
	ELFSignerOpts = internal.SignerOpts
)

func NewELFSigner(opts ...ELFSignerOpt) (Signer, error) {
	return internal.NewELFSigner(opts...)
}

func LevelFromName(name string) (slog.Level, error) {
	switch strings.ToLower(name) {
	case "info":
		return slog.LevelInfo, nil
	case "error":
		return slog.LevelError, nil
	case "debug":
		return slog.LevelDebug, nil
	case "warn", "warning":
		return slog.LevelWarn, nil
	default:
		return slog.Level(0), fmt.Errorf("unknown log level: %s", name)
	}
}

//go:embed spec.txt
var SelfSignedSpec []byte
