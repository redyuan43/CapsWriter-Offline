#!/usr/bin/env bash
set -euo pipefail

LOCAL_BACKEND_URL="${LOCAL_BACKEND_URL:-http://127.0.0.1:8001}"
SPARK_BACKEND_URL="${SPARK_BACKEND_URL:-http://spark-31d6.taild500c8.ts.net:8001}"

export NO_PROXY="${NO_PROXY:+$NO_PROXY,}127.0.0.1,localhost,spark-31d6.taild500c8.ts.net"
export no_proxy="${no_proxy:+$no_proxy,}127.0.0.1,localhost,spark-31d6.taild500c8.ts.net"

pkill -f "electron.*gui-client" || true
pkill -f "vite.*gui-client" || true

if curl -fsS --max-time 1 "${LOCAL_BACKEND_URL%/}/api/health" >/dev/null 2>&1; then
  echo "Detected local CapsWriter backend: $LOCAL_BACKEND_URL"
  ./start_client_only.sh "$LOCAL_BACKEND_URL"
else
  echo "Local backend not ready; falling back to Spark backend: $SPARK_BACKEND_URL"
  ./start_client_only.sh "$SPARK_BACKEND_URL"
fi
