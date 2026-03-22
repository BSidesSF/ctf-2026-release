package main

import (
	"crypto/tls"
	_ "embed"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"log"
	"net"
	"time"

	"see-two-challenge/internal/pki"
	"see-two-challenge/internal/protocol"
	"see-two-challenge/internal/store"
)

// Todo Add UUIDs here to block them server-side.
var blockedClientUUIDs = []string{
	"21f96e72-4e88-49a4-a1ff-2000db761089",
	"a2396e8c-56b7-415d-84f3-f00d488f34af",
	"8990c14f-26e7-4806-a49f-c0a9cc1416d4",
	"6cd5839d-0f6f-427e-93d2-3ace55bde06f",
}

const sinkholeMessage = "This client has been blocklisted and cannot communicate with the server"

//go:embed banner.txt
var startupBanner string

type serverState struct {
	store             *store.SQLiteStore
	inactivityTimeout time.Duration
	blockedClientIDs  map[string]struct{}
}

func newServerState(db *store.SQLiteStore, inactivityTimeout time.Duration, blockedUUIDs []string) *serverState {
	blocked := make(map[string]struct{}, len(blockedUUIDs))
	for _, id := range blockedUUIDs {
		if id == "" {
			continue
		}
		blocked[id] = struct{}{}
	}
	return &serverState{
		store:             db,
		inactivityTimeout: inactivityTimeout,
		blockedClientIDs:  blocked,
	}
}

func main() {
	// todo update the server address
	addr := flag.String("addr", "127.0.0.1:8443", "TCP listen address")
	certDir := flag.String("cert-dir", "certs", "directory containing generated mTLS certificates")
	dbPath := flag.String("db", "cmd/server/instance/see-two.db", "sqlite database path")
	inactivityTimeout := flag.Duration("inactive-after", 5*time.Minute, "how long before a client is marked inactive")
	flag.Parse()

	printStartupBanner()

	if err := pki.EnsureServerCertificates(*certDir); err != nil {
		log.Fatalf("certificate bootstrap failed: %v", err)
	}
	db, err := store.OpenSQLite(*dbPath)
	if err != nil {
		log.Fatalf("open sqlite db: %v", err)
	}
	defer func() {
		if err := db.Close(); err != nil {
			log.Printf("close sqlite db: %v", err)
		}
	}()

	tlsConfig, err := pki.LoadServerTLSConfig(*certDir)
	if err != nil {
		log.Fatalf("load server tls config: %v", err)
	}

	ln, err := net.Listen("tcp", *addr)
	if err != nil {
		log.Fatalf("listen: %v", err)
	}
	defer ln.Close()

	tlsListener := tls.NewListener(ln, tlsConfig)
	defer tlsListener.Close()

	state := newServerState(db, *inactivityTimeout, blockedClientUUIDs)
	log.Printf(
		"server listening on %s (inactive threshold: %s, db: %s, blocked_uuids: %d)",
		*addr,
		inactivityTimeout.String(),
		*dbPath,
		len(state.blockedClientIDs),
	)

	for {
		conn, err := tlsListener.Accept()
		if err != nil {
			if errors.Is(err, net.ErrClosed) {
				return
			}
			log.Printf("accept failed: %v", err)
			continue
		}

		go func(c net.Conn) {
			defer c.Close()
			if err := handleConn(c, state); err != nil {
				log.Printf("connection error: %v", err)
			}
		}(conn)
	}
}

func handleConn(conn net.Conn, state *serverState) error {
	if err := conn.SetDeadline(time.Now().Add(20 * time.Second)); err != nil {
		return fmt.Errorf("set deadline: %w", err)
	}

	dec := json.NewDecoder(conn)
	enc := json.NewEncoder(conn)

	var req protocol.Request
	if err := dec.Decode(&req); err != nil {
		if errors.Is(err, io.EOF) {
			return nil
		}
		return fmt.Errorf("decode request: %w", err)
	}

	if blockedID, blocked := state.sinkholedClientID(req); blocked {
		log.Printf("sinkholed client=%s request=%s remote=%s", blockedID, req.Type, conn.RemoteAddr().String())
		if err := enc.Encode(protocol.Response{OK: false, Error: sinkholeMessage}); err != nil {
			return fmt.Errorf("encode sinkhole response: %w", err)
		}
		return nil
	}

	resp := state.handleRequest(req)
	if err := enc.Encode(resp); err != nil {
		return fmt.Errorf("encode response: %w", err)
	}
	return nil
}

func (s *serverState) handleRequest(req protocol.Request) protocol.Response {
	now := time.Now().UTC()

	switch req.Type {
	case protocol.RequestRegister:
		if req.ClientID == "" {
			return protocol.Response{OK: false, Error: "client_id is required for register"}
		}
		created, err := s.store.RegisterClient(req.ClientID, now)
		if err != nil {
			log.Printf("register client=%s failed: %v", req.ClientID, err)
			return protocol.Response{OK: false, Error: "internal server error"}
		}
		if created {
			log.Printf("registered client=%s", req.ClientID)
		}
		return protocol.Response{OK: true, Message: "registered"}

	case protocol.RequestHeartbeat:
		if req.ClientID == "" {
			return protocol.Response{OK: false, Error: "client_id is required for heartbeat"}
		}
		exists, err := s.store.TouchClient(req.ClientID, now)
		if err != nil {
			log.Printf("heartbeat client=%s failed: %v", req.ClientID, err)
			return protocol.Response{OK: false, Error: "internal server error"}
		}
		if !exists {
			return protocol.Response{OK: false, Error: "unknown client; register first"}
		}
		return protocol.Response{OK: true, Message: "heartbeat accepted"}

	case protocol.RequestListClient:
		dbClients, err := s.store.ListClients()
		if err != nil {
			log.Printf("list clients failed: %v", err)
			return protocol.Response{OK: false, Error: "internal server error"}
		}
		clients := make([]protocol.ClientRecord, 0, len(dbClients))
		for _, client := range dbClients {
			active := now.Sub(client.LastSeen) <= s.inactivityTimeout
			clients = append(clients, protocol.ClientRecord{
				ID:           client.ID,
				RegisteredAt: client.RegisteredAt.Format(time.RFC3339),
				LastSeen:     client.LastSeen.Format(time.RFC3339),
				Active:       active,
			})
		}
		return protocol.Response{OK: true, Clients: clients}

	case protocol.RequestListFiles:
		targetClientID := req.TargetClientID
		if targetClientID == "" {
			targetClientID = req.ClientID
		}
		if targetClientID == "" {
			return protocol.Response{OK: false, Error: "target_client_id is required for list_files"}
		}
		uploads, err := s.store.ListUploadsByClient(targetClientID)
		if errors.Is(err, store.ErrNotFound) {
			return protocol.Response{OK: false, Error: "unknown client"}
		}
		if err != nil {
			log.Printf("list files target=%s failed: %v", targetClientID, err)
			return protocol.Response{OK: false, Error: "internal server error"}
		}
		files := make([]protocol.FileRecord, 0, len(uploads))
		for _, upload := range uploads {
			files = append(files, protocol.FileRecord{
				ClientID:   upload.ClientID,
				Filename:   upload.Filename,
				ObjectPath: upload.ObjectPath,
				Bytes:      upload.Bytes,
				UploadedAt: upload.UploadedAt.Format(time.RFC3339),
				LoggedAt:   upload.LoggedAt.Format(time.RFC3339),
			})
		}
		return protocol.Response{OK: true, Files: files}

	case protocol.RequestUploadLog:
		if req.ClientID == "" {
			return protocol.Response{OK: false, Error: "client_id is required for upload_log"}
		}
		uploadedAt := now
		if req.UploadedAt != "" {
			parsedUploadedAt, err := time.Parse(time.RFC3339, req.UploadedAt)
			if err == nil {
				uploadedAt = parsedUploadedAt.UTC()
			}
		}
		err := s.store.LogUpload(store.Upload{
			ClientID:   req.ClientID,
			Filename:   req.Filename,
			ObjectPath: req.ObjectPath,
			Bytes:      req.Bytes,
			UploadedAt: uploadedAt,
			LoggedAt:   now,
		})
		if errors.Is(err, store.ErrNotFound) {
			return protocol.Response{OK: false, Error: "unknown client; register first"}
		}
		if err != nil {
			log.Printf("upload log client=%s failed: %v", req.ClientID, err)
			return protocol.Response{OK: false, Error: "internal server error"}
		}
		log.Printf("upload client=%s file=%s object=%s bytes=%d uploaded_at=%s", req.ClientID, req.Filename, req.ObjectPath, req.Bytes, req.UploadedAt)
		return protocol.Response{OK: true, Message: "upload logged"}

	default:
		return protocol.Response{OK: false, Error: "unknown request type"}
	}
}

func (s *serverState) isBlocked(clientID string) bool {
	_, ok := s.blockedClientIDs[clientID]
	return ok
}

func (s *serverState) sinkholedClientID(req protocol.Request) (string, bool) {
	if req.ClientID != "" && s.isBlocked(req.ClientID) {
		return req.ClientID, true
	}
	return "", false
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
