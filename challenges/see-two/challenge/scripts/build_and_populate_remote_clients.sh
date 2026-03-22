#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

SERVER_ADDR="${SERVER_ADDR:-see-two-f2136f52.challenges.bsidessf.net:8443}"
CLIENT_BUILD_SERVER_ADDR="${CLIENT_BUILD_SERVER_ADDR:-$SERVER_ADDR}"
SERVER_NAME="${SERVER_NAME:-}"
HEARTBEAT="${HEARTBEAT:-5m}"

USERS=(alice bob charlie danny)

CLIENT_BIN_DIR="bin/clients"
INSTANCE_DIR="cmd/server/instance"
UUID_MAP_FILE="$INSTANCE_DIR/generated-remote-client-uuids.txt"

generate_uuid() {
  uuidgen | tr '[:upper:]' '[:lower:]'
}

run_client_upload_batch() {
  local client_bin="$1"
  local src_dir="$2"

  if [[ ! -d "$src_dir" ]]; then
    echo "source directory not found: $src_dir" >&2
    return 1
  fi

  local cmd_file
  cmd_file="$(mktemp)"

  find "$src_dir" -maxdepth 1 -type f ! -name '.DS_Store' | sort | while IFS= read -r file; do
    printf 'write file %s\n' "$file"
  done > "$cmd_file"
  echo "quit" >> "$cmd_file"

  local -a client_args=(
    -server "$SERVER_ADDR"
    -heartbeat "$HEARTBEAT"
  )

  if [[ -n "$SERVER_NAME" ]]; then
    client_args+=(-server-name "$SERVER_NAME")
  fi

  "$client_bin" "${client_args[@]}" < "$cmd_file"

  rm -f "$cmd_file"
}

mkdir -p "$CLIENT_BIN_DIR" "$INSTANCE_DIR"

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
  echo "Generated remote client UUIDs ($(date -u +%Y-%m-%dT%H:%M:%SZ))"
  echo "server $SERVER_ADDR"
  if [[ -n "$SERVER_NAME" ]]; then
    echo "server_name $SERVER_NAME"
  fi
  for idx in "${!USERS[@]}"; do
    echo "client_$((idx + 1)) ${USERS[$idx]} ${CLIENT_UUIDS[$idx]}"
  done
} > "$UUID_MAP_FILE"

for idx in "${!USERS[@]}"; do
  user="${USERS[$idx]}"
  client_bin="${CLIENT_BINS[$idx]}"
  src_dir="files/$user"

  echo "Running client $((idx + 1)) for $user; uploading files from $src_dir to $SERVER_ADDR"
  run_client_upload_batch "$client_bin" "$src_dir"
done

echo "Done."
echo "Client UUID map: $UUID_MAP_FILE"
