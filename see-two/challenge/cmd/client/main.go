package main

import (
	"bufio"
	"context"
	"crypto/sha256"
	"crypto/tls"
	_ "embed"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"log"
	"mime"
	"net"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"

	"cloud.google.com/go/storage"
	"github.com/google/uuid"
	"google.golang.org/api/option"

	"see-two-challenge/internal/pki"
	"see-two-challenge/internal/protocol"
)

// builtClientUUID and builtServerAddr are embedded in the client binary at build time.
// Override during build with:
//
//	go build -ldflags "-X main.builtClientUUID=<uuid> -X main.builtServerAddr=<host:port>"
var builtClientUUID = "11111111-1111-1111-1111-111111111111"

var builtServerAddr = "127.0.0.1:8443"

//go:embed banner.txt
var startupBanner string

type app struct {
	clientID      string
	serverAddr    string
	serverName    string
	certDir       string
	heartbeatFreq time.Duration
	bucket        string
	gcsCredsB64   string

	ctx    context.Context
	cancel context.CancelFunc

	gcsOnce   sync.Once
	gcsClient *storage.Client
	gcsErr    error
}

func main() {
	defaultServerAddr, err := resolveBuiltServerAddr()
	if err != nil {
		log.Fatalf("invalid built server address: %v", err)
	}

	serverAddr := flag.String("server", defaultServerAddr, "server address")
	serverName := flag.String("server-name", "", "TLS server name (defaults to host from -server)")
	certDir := flag.String("cert-dir", "", "directory containing mTLS certificates (defaults to embedded client bundle)")
	heartbeat := flag.Duration("heartbeat", 5*time.Minute, "heartbeat interval")
	bucket := flag.String("bucket", "see-two-ctf-artifacts", "GCS bucket name")
	gcsKey := flag.String("gcs-key", "cmd/client/see-two.txt", "path to base64-encoded GCS service-account key JSON")
	flag.Parse()

	printStartupBanner()

	if strings.TrimSpace(*certDir) != "" {
		if err := pki.EnsureClientCertificates(*certDir); err != nil {
			log.Fatalf("certificate bootstrap failed: %v", err)
		}
	}

	resolvedName := *serverName
	if resolvedName == "" {
		resolvedName = deriveServerName(*serverAddr)
	}

	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()

	clientID, err := resolveBuiltClientUUID()
	if err != nil {
		log.Fatalf("invalid built client UUID: %v", err)
	}

	a := &app{
		clientID:      clientID,
		serverAddr:    *serverAddr,
		serverName:    resolvedName,
		certDir:       *certDir,
		heartbeatFreq: *heartbeat,
		bucket:        *bucket,
		gcsCredsB64:   *gcsKey,
		ctx:           ctx,
		cancel:        cancel,
	}

	if err := a.register(); err != nil {
		log.Fatalf("register failed: %v", err)
	}
	log.Printf("registered as client UUID: %s", a.clientID)
	log.Printf("type 'help' to list commands")

	a.startHeartbeat()
	a.repl()

	if a.gcsClient != nil {
		if err := a.gcsClient.Close(); err != nil {
			log.Printf("close gcs client: %v", err)
		}
	}
}

func resolveBuiltClientUUID() (string, error) {
	id := strings.TrimSpace(builtClientUUID)
	if id == "" {
		return "", errors.New("builtClientUUID is empty")
	}
	if _, err := uuid.Parse(id); err != nil {
		return "", fmt.Errorf("builtClientUUID %q is not a valid UUID: %w", id, err)
	}
	return id, nil
}

func resolveBuiltServerAddr() (string, error) {
	addr := strings.TrimSpace(builtServerAddr)
	if addr == "" {
		return "", errors.New("builtServerAddr is empty")
	}
	if _, _, err := net.SplitHostPort(addr); err != nil {
		return "", fmt.Errorf("builtServerAddr %q is not a valid host:port: %w", addr, err)
	}
	return addr, nil
}

func printStartupBanner() {
	if startupBanner == "" {
		return
	}
	fmt.Print(startupBanner)
	if startupBanner[len(startupBanner)-1] != '\n' {
		fmt.Println()
	}
}

func deriveServerName(addr string) string {
	host, _, err := net.SplitHostPort(addr)
	if err != nil {
		return "localhost"
	}
	if host == "" || host == "0.0.0.0" || host == "::" {
		return "localhost"
	}
	if ip := net.ParseIP(host); ip != nil {
		if ip.IsUnspecified() {
			return "localhost"
		}
		return ip.String()
	}
	return host
}

func (a *app) register() error {
	_, err := a.sendRequest(protocol.Request{
		Type:     protocol.RequestRegister,
		ClientID: a.clientID,
	})
	return err
}

func (a *app) startHeartbeat() {
	ticker := time.NewTicker(a.heartbeatFreq)
	go func() {
		defer ticker.Stop()
		for {
			select {
			case <-a.ctx.Done():
				return
			case <-ticker.C:
				_, err := a.sendRequest(protocol.Request{Type: protocol.RequestHeartbeat, ClientID: a.clientID})
				if err != nil {
					log.Printf("heartbeat failed: %v", err)
					continue
				}
				log.Printf("heartbeat sent")
			}
		}
	}()
}

func (a *app) repl() {
	scanner := bufio.NewScanner(os.Stdin)
	for {
		fmt.Print("> ")
		if !scanner.Scan() {
			if err := scanner.Err(); err != nil {
				log.Printf("input error: %v", err)
			}
			a.cancel()
			return
		}
		line := strings.TrimSpace(scanner.Text())
		if line == "" {
			continue
		}

		switch {
		case line == "help":
			a.printHelp()
		case line == "list clients":
			a.listClients()
		case line == "list files":
			a.listFiles(a.clientID)
		case strings.HasPrefix(line, "list files "):
			targetUUID := strings.TrimSpace(strings.TrimPrefix(line, "list files "))
			if targetUUID == "" || strings.Contains(targetUUID, " ") {
				fmt.Println("usage: list files [uuid]")
				continue
			}
			a.listFiles(targetUUID)
		case strings.HasPrefix(line, "write file "):
			path := strings.TrimSpace(strings.TrimPrefix(line, "write file "))
			if path == "" {
				fmt.Println("usage: write file <filename>")
				continue
			}
			a.writeFile(path)
		case line == "exit" || line == "quit":
			a.cancel()
			return
		default:
			fmt.Println("unknown command; type 'help'")
		}
	}
}

func (a *app) printHelp() {
	fmt.Println("Available commands:")
	fmt.Println("  help                 - show this help")
	fmt.Println("  list clients         - list registered clients and active/inactive status")
	fmt.Println("  write file <path>    - upload a file to GCS")
	fmt.Println("  list files [uuid]    - list uploaded files from server DB for this UUID")
	fmt.Println("  exit | quit          - stop the client")
}

func (a *app) listClients() {
	resp, err := a.sendRequest(protocol.Request{
		Type:     protocol.RequestListClient,
		ClientID: a.clientID,
	})
	if err != nil {
		fmt.Printf("list clients failed: %v\n", err)
		return
	}

	if len(resp.Clients) == 0 {
		fmt.Println("no registered clients")
		return
	}

	fmt.Printf("%-38s %-8s %-20s %-20s\n", "CLIENT UUID", "ACTIVE", "LAST SEEN (UTC)", "REGISTERED (UTC)")
	for _, c := range resp.Clients {
		status := "inactive"
		if c.Active {
			status = "active"
		}
		fmt.Printf("%-38s %-8s %-20s %-20s\n", c.ID, status, c.LastSeen, c.RegisteredAt)
	}
}

func (a *app) writeFile(path string) {
	file, err := os.Open(path)
	if err != nil {
		fmt.Printf("open file failed: %v\n", err)
		return
	}
	defer file.Close()

	st, err := file.Stat()
	if err != nil {
		fmt.Printf("stat file failed: %v\n", err)
		return
	}
	if st.IsDir() {
		fmt.Println("path is a directory; expected a file")
		return
	}

	uploadedAt := time.Now().UTC()
	hash := sha256.Sum256([]byte(uploadedAt.Format(time.RFC3339Nano)))
	hashPath := hex.EncodeToString(hash[:])
	ext := strings.TrimPrefix(filepath.Ext(path), ".")
	objectPath := fmt.Sprintf("%s/%s", a.clientID, hashPath)
	if ext != "" {
		objectPath = fmt.Sprintf("%s.%s", objectPath, ext)
	}

	storageClient, err := a.getStorageClient()
	if err != nil {
		fmt.Printf("init GCS client failed: %v\n", err)
		return
	}

	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Minute)
	defer cancel()

	obj := storageClient.Bucket(a.bucket).Object(objectPath)
	writer := obj.NewWriter(ctx)
	writer.ContentType = mime.TypeByExtension(filepath.Ext(path))
	if writer.ContentType == "" {
		writer.ContentType = "application/octet-stream"
	}

	if _, err := io.Copy(writer, file); err != nil {
		_ = writer.Close()
		fmt.Printf("upload failed: %v\n", err)
		return
	}
	if err := writer.Close(); err != nil {
		fmt.Printf("upload finalize failed: %v\n", err)
		return
	}

	if err := obj.ACL().Set(ctx, storage.AllUsers, storage.RoleReader); err != nil {
		fmt.Printf("uploaded to gs://%s/%s\n", a.bucket, objectPath)
		fmt.Printf("warning: could not set public-read ACL: %v\n", err)
	} else {
		fmt.Printf("uploaded to gs://%s/%s\n", a.bucket, objectPath)
		fmt.Printf("public url: https://storage.googleapis.com/%s/%s\n", a.bucket, objectPath)
	}

	_, err = a.sendRequest(protocol.Request{
		Type:       protocol.RequestUploadLog,
		ClientID:   a.clientID,
		Filename:   filepath.Base(path),
		ObjectPath: objectPath,
		Bytes:      st.Size(),
		UploadedAt: uploadedAt.Format(time.RFC3339),
	})
	if err != nil {
		fmt.Printf("upload logged locally but server log update failed: %v\n", err)
	}
}

func (a *app) listFiles(targetUUID string) {
	resp, err := a.sendRequest(protocol.Request{
		Type:           protocol.RequestListFiles,
		ClientID:       a.clientID,
		TargetClientID: targetUUID,
	})
	if err != nil {
		fmt.Printf("list files failed: %v\n", err)
		return
	}
	if len(resp.Files) == 0 {
		fmt.Printf("no uploaded files found for client %s\n", targetUUID)
		return
	}

	fmt.Printf("%-38s %-22s %-8s %-20s %-20s\n", "CLIENT UUID", "FILENAME", "BYTES", "UPLOADED AT (UTC)", "LOGGED AT (UTC)")
	for _, file := range resp.Files {
		fmt.Printf("%-38s %-22s %-8d %-20s %-20s\n", file.ClientID, file.Filename, file.Bytes, file.UploadedAt, file.LoggedAt)
		fmt.Printf("  object: %s\n", file.ObjectPath)
	}
}

func (a *app) getStorageClient() (*storage.Client, error) {
	a.gcsOnce.Do(func() {
		ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
		defer cancel()
		credsJSON, err := a.readBase64CredentialsJSON()
		if err != nil {
			a.gcsErr = err
			return
		}
		a.gcsClient, a.gcsErr = storage.NewClient(ctx, option.WithCredentialsJSON(credsJSON))
	})
	if a.gcsErr != nil {
		return nil, a.gcsErr
	}
	return a.gcsClient, nil
}

func (a *app) readBase64CredentialsJSON() ([]byte, error) {
	encoded, err := os.ReadFile(a.gcsCredsB64)
	if err != nil {
		return nil, fmt.Errorf("read base64 credentials file %q: %w", a.gcsCredsB64, err)
	}

	// Trim whitespace/newlines so wrapped base64 text still decodes.
	encodedString := strings.Join(strings.Fields(string(encoded)), "")
	if encodedString == "" {
		return nil, fmt.Errorf("base64 credentials file %q is empty", a.gcsCredsB64)
	}

	decoded, err := base64.StdEncoding.DecodeString(encodedString)
	if err != nil {
		return nil, fmt.Errorf("decode base64 credentials file %q: %w", a.gcsCredsB64, err)
	}
	return decoded, nil
}

func (a *app) sendRequest(req protocol.Request) (protocol.Response, error) {
	tlsConfig, err := loadClientTLSConfig(a.certDir, a.serverName)
	if err != nil {
		return protocol.Response{}, fmt.Errorf("load client tls config: %w", err)
	}

	conn, err := tls.Dial("tcp", a.serverAddr, tlsConfig)
	if err != nil {
		return protocol.Response{}, fmt.Errorf("dial server: %w", err)
	}
	defer conn.Close()

	if err := conn.SetDeadline(time.Now().Add(20 * time.Second)); err != nil {
		return protocol.Response{}, fmt.Errorf("set deadline: %w", err)
	}

	enc := json.NewEncoder(conn)
	dec := json.NewDecoder(conn)

	if err := enc.Encode(req); err != nil {
		return protocol.Response{}, fmt.Errorf("send request: %w", err)
	}

	var resp protocol.Response
	if err := dec.Decode(&resp); err != nil {
		return protocol.Response{}, fmt.Errorf("read response: %w", err)
	}
	if !resp.OK {
		errMsg := resp.Error
		if errMsg == "" {
			errMsg = "request failed"
		}
		return resp, errors.New(errMsg)
	}
	return resp, nil
}

func loadClientTLSConfig(certDir, serverName string) (*tls.Config, error) {
	if strings.TrimSpace(certDir) != "" {
		return pki.LoadClientTLSConfig(certDir, serverName)
	}
	return pki.LoadClientTLSConfigFromPEM(embeddedCACertPEM, embeddedClientCertPEM, embeddedClientKeyPEM, serverName)
}
