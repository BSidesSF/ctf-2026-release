#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

SERVER_ADDR="${SERVER_ADDR:-127.0.0.1:8443}"
CLIENT_BUILD_SERVER_ADDR="${CLIENT_BUILD_SERVER_ADDR:-$SERVER_ADDR}"
DB_PATH="${DB_PATH:-cmd/server/instance/see-two.db}"
HEARTBEAT="${HEARTBEAT:-5m}"

USERS=(alice bob charlie danny)

SERVER_BIN="bin/server"
CLIENT_BIN_DIR="bin/clients"
INSTANCE_DIR="cmd/server/instance"
INITIAL_SERVER_LOG="$INSTANCE_DIR/server-initial.log"
RESTARTED_SERVER_LOG="$INSTANCE_DIR/server-restarted-blocked.log"
UUID_MAP_FILE="$INSTANCE_DIR/generated-client-uuids.txt"

SERVER_PID=""

cleanup() {
  if [[ -n "$SERVER_PID" ]] && kill -0 "$SERVER_PID" >/dev/null 2>&1; then
    kill "$SERVER_PID" >/dev/null 2>&1 || true
    wait "$SERVER_PID" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT INT TERM

generate_uuid() {
  uuidgen | tr '[:upper:]' '[:lower:]'
}

wait_for_tcp() {
  local host="$1"
  local port="$2"
  local attempts="${3:-30}"

  for ((i = 1; i <= attempts; i++)); do
    if nc -z "$host" "$port" >/dev/null 2>&1; then
      return 0
    fi
    sleep 0.5
  done
  return 1
}

update_blocked_uuid_list() {
  local server_file="$1"
  local uuids_csv="$2"
  local tmp
  tmp="$(mktemp)"

  awk -v uuids="$uuids_csv" '
    BEGIN {
      n = split(uuids, a, ",")
      replaced = 0
      skipping = 0
    }
    {
      if (!replaced && $0 ~ /^var blockedClientUUIDs = \[\]string\{$/) {
        print "var blockedClientUUIDs = []string{"
        for (i = 1; i <= n; i++) {
          if (a[i] != "") {
            printf "\t\"%s\",\n", a[i]
          }
        }
        print "}"
        replaced = 1
        skipping = 1
        next
      }

      if (skipping) {
        if ($0 ~ /^\}$/) {
          skipping = 0
        }
        next
      }

      print
    }
    END {
      if (!replaced) {
        print "blockedClientUUIDs array not found in cmd/server/main.go" > "/dev/stderr"
        exit 1
      }
    }
  ' "$server_file" > "$tmp"

  mv "$tmp" "$server_file"
}

run_client_upload_batch() {
  local client_bin="$1"
  local src_dir="$2"
  local out_log="$3"

  if [[ ! -d "$src_dir" ]]; then
    echo "source directory not found: $src_dir" >&2
    return 1
  fi

  local cmd_file
  cmd_file="$(mktemp)"

  find "$src_dir" -maxdepth 1 -type f | sort | while IFS= read -r file; do
    printf 'write file %s\n' "$file"
  done > "$cmd_file"
  echo "quit" >> "$cmd_file"

  "$client_bin" -server "$SERVER_ADDR" -heartbeat "$HEARTBEAT" < "$cmd_file" > "$out_log" 2>&1

  rm -f "$cmd_file"
}

mkdir -p "$CLIENT_BIN_DIR" "$INSTANCE_DIR"

echo "Removing existing database files (if any)..."
rm -f "$DB_PATH" "${DB_PATH}-wal" "${DB_PATH}-shm"

echo "Building server binary..."
go build -o "$SERVER_BIN" ./cmd/server

declare -a CLIENT_UUIDS=()
declare -a CLIENT_BINS=()

for idx in "${!USERS[@]}"; do
  uuid="$(generate_uuid)"
  user="${USERS[$idx]}"
  client_bin="$CLIENT_BIN_DIR/client_$((idx + 1))_${user}"

  CLIENT_UUIDS+=("$uuid")
  CLIENT_BINS+=("$client_bin")

  echo "Building client for $user with UUID $uuid and default server $CLIENT_BUILD_SERVER_ADDR"
  go build -ldflags "-X main.builtClientUUID=$uuid -X main.builtServerAddr=$CLIENT_BUILD_SERVER_ADDR" -o "$client_bin" ./cmd/client
done

{
  echo "Generated client UUIDs ($(date -u +%Y-%m-%dT%H:%M:%SZ))"
  for idx in "${!USERS[@]}"; do
    echo "client_$((idx + 1)) ${USERS[$idx]} ${CLIENT_UUIDS[$idx]}"
  done
} > "$UUID_MAP_FILE"

echo "Starting initial server on $SERVER_ADDR"
"$SERVER_BIN" -addr "$SERVER_ADDR" -db "$DB_PATH" > "$INITIAL_SERVER_LOG" 2>&1 &
SERVER_PID=$!

host="${SERVER_ADDR%:*}"
port="${SERVER_ADDR##*:}"
if ! wait_for_tcp "$host" "$port" 40; then
  echo "Server did not become ready at $SERVER_ADDR" >&2
  exit 1
fi

for idx in "${!USERS[@]}"; do
  user="${USERS[$idx]}"
  client_bin="${CLIENT_BINS[$idx]}"
  src_dir="files/$user"
  client_log="$INSTANCE_DIR/client_$((idx + 1))_${user}.log"

  echo "Running client $((idx + 1)) for $user; uploading files from $src_dir"
  run_client_upload_batch "$client_bin" "$src_dir" "$client_log"
done

echo "Stopping initial server..."
kill "$SERVER_PID" >/dev/null 2>&1 || true
wait "$SERVER_PID" >/dev/null 2>&1 || true
SERVER_PID=""

uuids_csv="$(IFS=,; echo "${CLIENT_UUIDS[*]}")"
echo "Updating blockedClientUUIDs in cmd/server/main.go"
update_blocked_uuid_list "cmd/server/main.go" "$uuids_csv"
gofmt -w cmd/server/main.go

echo "Rebuilding server with updated blocked UUID list..."
go build -o "$SERVER_BIN" ./cmd/server

echo "Restarting server with blocked UUIDs on $SERVER_ADDR"
nohup "$SERVER_BIN" -addr "$SERVER_ADDR" -db "$DB_PATH" > "$RESTARTED_SERVER_LOG" 2>&1 &
restarted_pid=$!
SERVER_PID="$restarted_pid"

if ! wait_for_tcp "$host" "$port" 40; then
  echo "Restarted server did not become ready at $SERVER_ADDR" >&2
  exit 1
fi

echo "Stopping restarted server..."
kill "$restarted_pid" >/dev/null 2>&1 || true
wait "$restarted_pid" >/dev/null 2>&1 || true
SERVER_PID=""

echo "Done."
echo "Restarted server PID (stopped): $restarted_pid"
echo "Initial server log: $INITIAL_SERVER_LOG"
echo "Restarted server log: $RESTARTED_SERVER_LOG"
echo "Client UUID map: $UUID_MAP_FILE"
echo "Blocked UUIDs now set in cmd/server/main.go:"
for idx in "${!USERS[@]}"; do
  echo "  ${USERS[$idx]} -> ${CLIENT_UUIDS[$idx]}"
done
