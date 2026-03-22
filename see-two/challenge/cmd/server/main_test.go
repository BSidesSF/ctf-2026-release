package main

import (
	"testing"
	"time"

	"see-two-challenge/internal/protocol"
	"see-two-challenge/internal/store"
)

func TestSinkholedClientIDIgnoresBlockedListFilesTarget(t *testing.T) {
	state := newServerState(nil, time.Minute, []string{"blocked-target"})

	if blockedID, blocked := state.sinkholedClientID(protocol.Request{
		Type:           protocol.RequestListFiles,
		ClientID:       "valid-client",
		TargetClientID: "blocked-target",
	}); blocked {
		t.Fatalf("sinkholed list_files target unexpectedly: blockedID=%q", blockedID)
	}
}

func TestSinkholedClientIDRejectsBlockedCaller(t *testing.T) {
	state := newServerState(nil, time.Minute, []string{"blocked-client"})

	blockedID, blocked := state.sinkholedClientID(protocol.Request{
		Type:           protocol.RequestListFiles,
		ClientID:       "blocked-client",
		TargetClientID: "other-client",
	})
	if !blocked {
		t.Fatal("blocked caller should be sinkholed")
	}
	if blockedID != "blocked-client" {
		t.Fatalf("blockedID = %q, want %q", blockedID, "blocked-client")
	}
}

func TestHandleRequestListFilesAllowsBlockedTarget(t *testing.T) {
	db, err := store.OpenSQLite(t.TempDir() + "/see-two.db")
	if err != nil {
		t.Fatalf("OpenSQLite returned error: %v", err)
	}
	defer db.Close()

	now := time.Date(2026, 3, 20, 8, 0, 0, 0, time.UTC)
	if _, err := db.RegisterClient("valid-client", now); err != nil {
		t.Fatalf("RegisterClient(valid-client) returned error: %v", err)
	}
	if _, err := db.RegisterClient("blocked-target", now); err != nil {
		t.Fatalf("RegisterClient(blocked-target) returned error: %v", err)
	}
	if err := db.LogUpload(store.Upload{
		ClientID:   "blocked-target",
		Filename:   "flag.txt",
		ObjectPath: "blocked-target/object.txt",
		Bytes:      12,
		UploadedAt: now,
		LoggedAt:   now,
	}); err != nil {
		t.Fatalf("LogUpload returned error: %v", err)
	}

	state := newServerState(db, time.Minute, []string{"blocked-target"})
	resp := state.handleRequest(protocol.Request{
		Type:           protocol.RequestListFiles,
		ClientID:       "valid-client",
		TargetClientID: "blocked-target",
	})
	if !resp.OK {
		t.Fatalf("handleRequest returned error: %q", resp.Error)
	}
	if len(resp.Files) != 1 {
		t.Fatalf("len(resp.Files) = %d, want 1", len(resp.Files))
	}
	if resp.Files[0].ClientID != "blocked-target" {
		t.Fatalf("resp.Files[0].ClientID = %q, want %q", resp.Files[0].ClientID, "blocked-target")
	}
}
