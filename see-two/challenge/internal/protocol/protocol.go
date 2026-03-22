package protocol

const (
	RequestRegister   = "register"
	RequestHeartbeat  = "heartbeat"
	RequestListClient = "list_clients"
	RequestListFiles  = "list_files"
	RequestUploadLog  = "upload_log"
)

type Request struct {
	Type           string `json:"type"`
	ClientID       string `json:"client_id,omitempty"`
	TargetClientID string `json:"target_client_id,omitempty"`
	Filename       string `json:"filename,omitempty"`
	ObjectPath     string `json:"object_path,omitempty"`
	Bytes          int64  `json:"bytes,omitempty"`
	UploadedAt     string `json:"uploaded_at,omitempty"`
}

type ClientRecord struct {
	ID           string `json:"id"`
	RegisteredAt string `json:"registered_at"`
	LastSeen     string `json:"last_seen"`
	Active       bool   `json:"active"`
}

type FileRecord struct {
	ClientID   string `json:"client_id"`
	Filename   string `json:"filename"`
	ObjectPath string `json:"object_path"`
	Bytes      int64  `json:"bytes"`
	UploadedAt string `json:"uploaded_at"`
	LoggedAt   string `json:"logged_at"`
}

type Response struct {
	OK      bool           `json:"ok"`
	Message string         `json:"message,omitempty"`
	Error   string         `json:"error,omitempty"`
	Clients []ClientRecord `json:"clients,omitempty"`
	Files   []FileRecord   `json:"files,omitempty"`
}
