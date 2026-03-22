package store

import (
	"database/sql"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"time"

	_ "modernc.org/sqlite"
)

var ErrNotFound = errors.New("not found")

type Client struct {
	ID           string
	RegisteredAt time.Time
	LastSeen     time.Time
}

type Upload struct {
	ClientID   string
	Filename   string
	ObjectPath string
	Bytes      int64
	UploadedAt time.Time
	LoggedAt   time.Time
}

type SQLiteStore struct {
	db *sql.DB
}

func OpenSQLite(path string) (*SQLiteStore, error) {
	if path == "" {
		return nil, errors.New("sqlite path is required")
	}

	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return nil, fmt.Errorf("create sqlite directory: %w", err)
	}

	db, err := sql.Open("sqlite", path)
	if err != nil {
		return nil, fmt.Errorf("open sqlite db: %w", err)
	}

	s := &SQLiteStore{db: db}
	if err := s.configure(); err != nil {
		_ = db.Close()
		return nil, err
	}
	if err := s.migrate(); err != nil {
		_ = db.Close()
		return nil, err
	}
	return s, nil
}

func (s *SQLiteStore) Close() error {
	if s == nil || s.db == nil {
		return nil
	}
	return s.db.Close()
}

func (s *SQLiteStore) configure() error {
	pragmas := []string{
		"PRAGMA foreign_keys = ON",
		"PRAGMA journal_mode = WAL",
		"PRAGMA busy_timeout = 5000",
	}
	for _, stmt := range pragmas {
		if _, err := s.db.Exec(stmt); err != nil {
			return fmt.Errorf("apply %q: %w", stmt, err)
		}
	}
	return nil
}

func (s *SQLiteStore) migrate() error {
	const schema = `
CREATE TABLE IF NOT EXISTS clients (
    id TEXT PRIMARY KEY,
    registered_at TEXT NOT NULL,
    last_seen TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS uploads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id TEXT NOT NULL,
    filename TEXT NOT NULL,
    object_path TEXT NOT NULL,
    bytes INTEGER NOT NULL,
    uploaded_at TEXT NOT NULL,
    logged_at TEXT NOT NULL,
    FOREIGN KEY (client_id) REFERENCES clients(id)
);

CREATE INDEX IF NOT EXISTS idx_uploads_client_id ON uploads(client_id);
`
	if _, err := s.db.Exec(schema); err != nil {
		return fmt.Errorf("migrate sqlite schema: %w", err)
	}
	return nil
}

func (s *SQLiteStore) RegisterClient(clientID string, now time.Time) (bool, error) {
	now = now.UTC()
	tx, err := s.db.Begin()
	if err != nil {
		return false, fmt.Errorf("begin tx: %w", err)
	}
	defer func() { _ = tx.Rollback() }()

	var existing string
	err = tx.QueryRow(`SELECT id FROM clients WHERE id = ?`, clientID).Scan(&existing)
	if err != nil && !errors.Is(err, sql.ErrNoRows) {
		return false, fmt.Errorf("select client: %w", err)
	}

	created := false
	if errors.Is(err, sql.ErrNoRows) {
		created = true
		if _, err := tx.Exec(`INSERT INTO clients(id, registered_at, last_seen) VALUES(?, ?, ?)`, clientID, now.Format(time.RFC3339), now.Format(time.RFC3339)); err != nil {
			return false, fmt.Errorf("insert client: %w", err)
		}
	} else {
		if _, err := tx.Exec(`UPDATE clients SET last_seen = ? WHERE id = ?`, now.Format(time.RFC3339), clientID); err != nil {
			return false, fmt.Errorf("update client: %w", err)
		}
	}

	if err := tx.Commit(); err != nil {
		return false, fmt.Errorf("commit tx: %w", err)
	}
	return created, nil
}

func (s *SQLiteStore) TouchClient(clientID string, now time.Time) (bool, error) {
	now = now.UTC()
	res, err := s.db.Exec(`UPDATE clients SET last_seen = ? WHERE id = ?`, now.Format(time.RFC3339), clientID)
	if err != nil {
		return false, fmt.Errorf("update heartbeat: %w", err)
	}
	n, err := res.RowsAffected()
	if err != nil {
		return false, fmt.Errorf("rows affected: %w", err)
	}
	return n > 0, nil
}

func (s *SQLiteStore) ListClients() ([]Client, error) {
	rows, err := s.db.Query(`SELECT id, registered_at, last_seen FROM clients ORDER BY id ASC`)
	if err != nil {
		return nil, fmt.Errorf("query clients: %w", err)
	}
	defer rows.Close()

	clients := make([]Client, 0)
	for rows.Next() {
		var c Client
		var registeredAt string
		var lastSeen string
		if err := rows.Scan(&c.ID, &registeredAt, &lastSeen); err != nil {
			return nil, fmt.Errorf("scan client: %w", err)
		}
		parsedRegisteredAt, err := time.Parse(time.RFC3339, registeredAt)
		if err != nil {
			return nil, fmt.Errorf("parse registered_at for %s: %w", c.ID, err)
		}
		parsedLastSeen, err := time.Parse(time.RFC3339, lastSeen)
		if err != nil {
			return nil, fmt.Errorf("parse last_seen for %s: %w", c.ID, err)
		}
		c.RegisteredAt = parsedRegisteredAt
		c.LastSeen = parsedLastSeen
		clients = append(clients, c)
	}

	if err := rows.Err(); err != nil {
		return nil, fmt.Errorf("iterate clients: %w", err)
	}
	return clients, nil
}

func (s *SQLiteStore) LogUpload(upload Upload) error {
	upload.LoggedAt = upload.LoggedAt.UTC()
	upload.UploadedAt = upload.UploadedAt.UTC()

	tx, err := s.db.Begin()
	if err != nil {
		return fmt.Errorf("begin tx: %w", err)
	}
	defer func() { _ = tx.Rollback() }()

	res, err := tx.Exec(`UPDATE clients SET last_seen = ? WHERE id = ?`, upload.LoggedAt.Format(time.RFC3339), upload.ClientID)
	if err != nil {
		return fmt.Errorf("touch client during upload log: %w", err)
	}
	n, err := res.RowsAffected()
	if err != nil {
		return fmt.Errorf("rows affected: %w", err)
	}
	if n == 0 {
		return ErrNotFound
	}

	if _, err := tx.Exec(
		`INSERT INTO uploads(client_id, filename, object_path, bytes, uploaded_at, logged_at) VALUES(?, ?, ?, ?, ?, ?)`,
		upload.ClientID,
		upload.Filename,
		upload.ObjectPath,
		upload.Bytes,
		upload.UploadedAt.Format(time.RFC3339),
		upload.LoggedAt.Format(time.RFC3339),
	); err != nil {
		return fmt.Errorf("insert upload: %w", err)
	}

	if err := tx.Commit(); err != nil {
		return fmt.Errorf("commit tx: %w", err)
	}
	return nil
}

func (s *SQLiteStore) ListUploadsByClient(clientID string) ([]Upload, error) {
	var exists int
	if err := s.db.QueryRow(`SELECT 1 FROM clients WHERE id = ?`, clientID).Scan(&exists); err != nil {
		if errors.Is(err, sql.ErrNoRows) {
			return nil, ErrNotFound
		}
		return nil, fmt.Errorf("check client exists: %w", err)
	}

	rows, err := s.db.Query(`
SELECT client_id, filename, object_path, bytes, uploaded_at, logged_at
FROM uploads
WHERE client_id = ?
ORDER BY logged_at DESC, id DESC
`, clientID)
	if err != nil {
		return nil, fmt.Errorf("query uploads: %w", err)
	}
	defer rows.Close()

	uploads := make([]Upload, 0)
	for rows.Next() {
		var u Upload
		var uploadedAt string
		var loggedAt string
		if err := rows.Scan(&u.ClientID, &u.Filename, &u.ObjectPath, &u.Bytes, &uploadedAt, &loggedAt); err != nil {
			return nil, fmt.Errorf("scan upload: %w", err)
		}
		parsedUploadedAt, err := time.Parse(time.RFC3339, uploadedAt)
		if err != nil {
			return nil, fmt.Errorf("parse uploaded_at for %s: %w", u.ClientID, err)
		}
		parsedLoggedAt, err := time.Parse(time.RFC3339, loggedAt)
		if err != nil {
			return nil, fmt.Errorf("parse logged_at for %s: %w", u.ClientID, err)
		}
		u.UploadedAt = parsedUploadedAt
		u.LoggedAt = parsedLoggedAt
		uploads = append(uploads, u)
	}

	if err := rows.Err(); err != nil {
		return nil, fmt.Errorf("iterate uploads: %w", err)
	}
	return uploads, nil
}
