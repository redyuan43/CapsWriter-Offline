#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd)"
GUI_DIR="$SCRIPT_DIR/gui-client"

BACKEND_URL_INPUT="${1:-${BACKEND_URL:-}}"
if [[ -z "$BACKEND_URL_INPUT" ]]; then
  cat <<'EOF'
Usage:
  ./start_client_only.sh <backend-url>

Example:
  ./start_client_only.sh http://192.168.1.23:8001

You can also use:
  BACKEND_URL=http://192.168.1.23:8001 ./start_client_only.sh
EOF
  exit 1
fi

BACKEND_URL_NORMALIZED="${BACKEND_URL_INPUT%/}"
if [[ "$BACKEND_URL_NORMALIZED" =~ ^https://.+:8001$ ]]; then
  echo "Detected HTTPS on port 8001; CapsWriter backend on :8001 serves plain HTTP. Falling back to HTTP."
  BACKEND_URL_NORMALIZED="http://${BACKEND_URL_NORMALIZED#https://}"
fi
USER_CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
APP_DATA_DIR="$USER_CONFIG_HOME/speech-transcription"
DB_PATH="$APP_DATA_DIR/transcriptions.db"

mkdir -p "$APP_DATA_DIR"

python3 - "$DB_PATH" "$BACKEND_URL_NORMALIZED" <<'PY'
import json
import sqlite3
import sys
from pathlib import Path

db_path = Path(sys.argv[1])
backend_url = sys.argv[2]
db_path.parent.mkdir(parents=True, exist_ok=True)

conn = sqlite3.connect(db_path)
try:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS settings (
          key TEXT PRIMARY KEY,
          value TEXT,
          updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.execute(
        """
        INSERT INTO settings (key, value, updated_at)
        VALUES (?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(key) DO UPDATE SET
          value=excluded.value,
          updated_at=CURRENT_TIMESTAMP
        """,
        ("backend_url", json.dumps(backend_url)),
    )
    conn.commit()
finally:
    conn.close()
PY

echo "Using Spark backend: $BACKEND_URL_NORMALIZED"
cd "$GUI_DIR"
BACKEND_URL="$BACKEND_URL_NORMALIZED" \
VITE_BACKEND_URL="$BACKEND_URL_NORMALIZED" \
npm run dev
