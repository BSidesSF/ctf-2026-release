# see-two TCP mTLS client/server

This challenge now contains a Go TCP server and client that use mTLS, client UUID registration, heartbeat-based active/inactive tracking, and GCS file operations.

## Features

- TCP + mTLS between client and server
- SQLite-backed server state so clients/uploads persist across server restarts
- Client uses a UUID embedded at build time and registers with the server
- `list clients` shows all registered clients and whether they are `active` or `inactive`
- Client sends heartbeats every 5 minutes by default
- If no heartbeat is received for 5 minutes, server reports that client as `inactive`
- `write file <filename>` uploads to bucket `see-two-ctf-artifacts`
- Upload path format: `<UUID>/<hash_of_creation_time>.<file_format>`
- After successful upload, client sends upload metadata to server; server stores it in SQLite
- `list files [uuid]` reads uploaded-file history from server SQLite (default is current client)
- `help` prints all available client commands

## Layout

- `cmd/server/main.go`: TCP+mTLS server with client registry and upload logging
- `internal/store/sqlite.go`: SQLite schema + persistence for clients and uploads
- `cmd/client/main.go`: interactive client CLI, heartbeat loop, and GCS upload/list
- `internal/pki/pki.go`: local CA/server/client cert generation and TLS config loading
- `internal/protocol/protocol.go`: shared wire message types

## Run

Start the server:

```bash
go run ./cmd/server
```

Optional server flags:

- `-db cmd/server/instance/see-two.db`
- `-inactive-after 5m`

Start a client (new terminal):

```bash
go run ./cmd/client
```

Build client with a specific embedded UUID and default server address:

```bash
go build -ldflags "-X main.builtClientUUID=<uuid> -X main.builtServerAddr=<host:port>" -o bin/client ./cmd/client
```

`-server` still overrides the embedded address at runtime. If the server certificate name does not match the host in `builtServerAddr`, pass `-server-name` explicitly.

Built client binaries also carry the default client CA/client cert/client key bundle. `-cert-dir <dir>` remains available as an override if you need to point at a different cert set.

The client supports:

- `help`
- `list clients`
- `write file <filename>`
- `list files [uuid]`
- `exit` / `quit`

## Docker

Start server only:

```bash
docker compose up --build server
```

## Notes

- Default GCS key path is `cmd/client/see-two.txt` (base64-encoded service-account JSON).
- Default bucket is `see-two-ctf-artifacts`.
- Server certs are generated on first run into `certs/` automatically when no bundle is present. Client binaries use the embedded client cert bundle by default.
- Server UUID blocking is configured in `cmd/server/main.go` via the `blockedClientUUIDs` array.
