#!/bin/bash
# CapsWriter 开发栈后台启动器

set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GUI_DIR="$SCRIPT_DIR/gui-client"

APP_NAME="capswriter-dev"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/$APP_NAME"
LOG_DIR="$STATE_DIR/logs"
RUN_DIR="$STATE_DIR/run"
LAUNCHER_LOG="$LOG_DIR/launcher.log"
TTS_LOG="$LOG_DIR/tts.log"
ASR_LOG="$LOG_DIR/asr.log"
GUI_LOG="$LOG_DIR/gui.log"
ASR_TUNNEL_LOG="$LOG_DIR/asr-tunnel.log"
TTS_PID_FILE="$RUN_DIR/tts.pid"
ASR_PID_FILE="$RUN_DIR/asr.pid"
GUI_PID_FILE="$RUN_DIR/gui.pid"
ASR_TUNNEL_PID_FILE="$RUN_DIR/asr-tunnel.pid"
STARTED_AT_FILE="$RUN_DIR/started_at"

LOG_ROTATE_BYTES=$((20 * 1024 * 1024))
STATE_READY=0
RUNTIME_CONTRACT_FILE="${CAPS_RUNTIME_CONTRACT:-$SCRIPT_DIR/runtime.env}"

if command -v python3 >/dev/null 2>&1; then
  SYSTEM_PYTHON="python3"
elif command -v python >/dev/null 2>&1; then
  SYSTEM_PYTHON="python"
else
  echo "错误: 未找到 python3/python，请先安装 Python"
  exit 1
fi

normalize_bool_01() {
  local raw="${1-}"
  raw="${raw#"${raw%%[![:space:]]*}"}"
  raw="${raw%"${raw##*[![:space:]]}"}"
  raw="$(printf '%s' "$raw" | tr '[:upper:]' '[:lower:]')"
  case "$raw" in
    0|false|no|off)
      printf '0'
      ;;
    *)
      printf '1'
      ;;
  esac
}

CAPS_SKIP_RUNTIME_CONTRACT="$(normalize_bool_01 "${CAPS_SKIP_RUNTIME_CONTRACT:-0}")"

load_runtime_contract() {
  if [ "$CAPS_SKIP_RUNTIME_CONTRACT" = "1" ]; then
    return 0
  fi
  if [ -f "$RUNTIME_CONTRACT_FILE" ]; then
    # shellcheck disable=SC1090
    source "$RUNTIME_CONTRACT_FILE"
  fi
}

validate_runtime_contract() {
  if [ "$CAPS_SKIP_RUNTIME_CONTRACT" = "1" ]; then
    return 0
  fi
  if [ -n "${CONTRACT_ASR_PYTHON:-}" ] && [ "$ASR_PYTHON" != "$CONTRACT_ASR_PYTHON" ]; then
    log ERROR "ASR runtime contract mismatch: resolved=$ASR_PYTHON contract=$CONTRACT_ASR_PYTHON"
    exit 1
  fi
  if [ -n "${CONTRACT_ASR_DEVICE:-}" ] && [ "$ASR_DEVICE_EFFECTIVE" != "$CONTRACT_ASR_DEVICE" ]; then
    log ERROR "ASR device contract mismatch: resolved=$ASR_DEVICE_EFFECTIVE contract=$CONTRACT_ASR_DEVICE"
    exit 1
  fi
  if [ -n "${CONTRACT_TTS_PYTHON:-}" ] && is_local_tts_service_url "$TTS_SERVICE_URL_EFFECTIVE" && [ "$TTS_PYTHON" != "$CONTRACT_TTS_PYTHON" ]; then
    log ERROR "TTS runtime contract mismatch: resolved=$TTS_PYTHON contract=$CONTRACT_TTS_PYTHON"
    exit 1
  fi
}

is_local_tts_service_url() {
  local url="${1-}"
  case "$url" in
    ""|"http://127.0.0.1:${TTS_API_PORT}"|"http://localhost:${TTS_API_PORT}"|"https://127.0.0.1:${TTS_API_PORT}"|"https://localhost:${TTS_API_PORT}")
      return 0
      ;;
    *)
      return 1
      ;;
  esac
}

PREFERRED_TTS_PYTHON="${PREFERRED_TTS_PYTHON:-python3.11}"
HTTP_API_PORT="${HTTP_API_PORT:-8001}"
TTS_API_PORT="${TTS_API_PORT:-8002}"
VITE_DEV_PORT="${VITE_DEV_PORT:-5175}"
ENABLE_TTS="$(normalize_bool_01 "${TTS_ENABLED:-${ENABLE_TTS:-1}}")"
TTS_ENABLED="$ENABLE_TTS"
TTS_SERVICE_URL_EFFECTIVE="${TTS_SERVICE_URL:-http://127.0.0.1:${TTS_API_PORT}}"
TTS_DEVICE="${TTS_DEVICE:-cuda:0}"
TTS_CUDA_DTYPE="${TTS_CUDA_DTYPE:-auto}"
TTS_LOAD_IN_4BIT="${TTS_LOAD_IN_4BIT:-0}"
TTS_QUANT_BACKEND="${TTS_QUANT_BACKEND:-bitsandbytes}"
SKIP_TTS_CHECK="${SKIP_TTS_CHECK:-0}"
SKIP_FLASH_ATTN="${SKIP_FLASH_ATTN:-0}"
TTS_READY_TIMEOUT_SEC="${TTS_READY_TIMEOUT_SEC:-240}"
ASR_READY_TIMEOUT_SEC="${ASR_READY_TIMEOUT_SEC:-120}"
FLASH_ATTN_MAX_JOBS="${FLASH_ATTN_MAX_JOBS:-}"
TTS_PARALLEL_WORKERS="${TTS_PARALLEL_WORKERS:-3}"
TTS_PARALLEL_MIN_WORKERS="${TTS_PARALLEL_MIN_WORKERS:-2}"
ASR_REMOTE_ENABLED="$(normalize_bool_01 "${ASR_REMOTE_ENABLED:-0}")"
ASR_REMOTE_SSH_HOST="${ASR_REMOTE_SSH_HOST:-dgx}"
ASR_REMOTE_SSH_PORT="${ASR_REMOTE_SSH_PORT:-}"
ASR_REMOTE_BIND_HOST="${ASR_REMOTE_BIND_HOST:-127.0.0.1}"
ASR_REMOTE_PORT="${ASR_REMOTE_PORT:-8001}"
ASR_REMOTE_TUNNEL_PORT="${ASR_REMOTE_TUNNEL_PORT:-18001}"
ASR_REMOTE_TIMEOUT_SEC="${ASR_REMOTE_TIMEOUT_SEC:-120}"
ASR_REMOTE_BASE_URL="${ASR_REMOTE_BASE_URL:-http://127.0.0.1:${ASR_REMOTE_TUNNEL_PORT}}"
ASR_REMOTE_FALLBACK_TO_LOCAL="$(normalize_bool_01 "${ASR_REMOTE_FALLBACK_TO_LOCAL:-1}")"

export HTTP_API_PORT TTS_API_PORT VITE_DEV_PORT
export ENABLE_TTS TTS_ENABLED TTS_SERVICE_URL="$TTS_SERVICE_URL_EFFECTIVE"
export TTS_DEVICE TTS_CUDA_DTYPE TTS_LOAD_IN_4BIT TTS_QUANT_BACKEND
export SKIP_TTS_CHECK SKIP_FLASH_ATTN TTS_READY_TIMEOUT_SEC ASR_READY_TIMEOUT_SEC FLASH_ATTN_MAX_JOBS
export TTS_PARALLEL_WORKERS TTS_PARALLEL_MIN_WORKERS
export ELECTRON_DISABLE_SANDBOX=1
export OLLAMA_MODELS="$SCRIPT_DIR/models/ollama"
export ASR_REMOTE_ENABLED ASR_REMOTE_SSH_HOST ASR_REMOTE_SSH_PORT ASR_REMOTE_BIND_HOST ASR_REMOTE_PORT
export ASR_REMOTE_TUNNEL_PORT ASR_REMOTE_TIMEOUT_SEC ASR_REMOTE_BASE_URL
export ASR_REMOTE_FALLBACK_TO_LOCAL

load_runtime_contract

ASR_DEVICE_EFFECTIVE="${ASR_DEVICE:-${QWEN_ASR_DEVICE:-${CONTRACT_ASR_DEVICE:-cuda}}}"
ASR_PYTHON_OVERRIDE="${ASR_PYTHON_OVERRIDE:-}"
VENV_ASR="$SCRIPT_DIR/${CONTRACT_ASR_ENV_DIR_NAME:-amd_asr}"
if [ -n "$ASR_PYTHON_OVERRIDE" ]; then
  ASR_PYTHON="$ASR_PYTHON_OVERRIDE"
elif [ -n "${CONTRACT_ASR_PYTHON:-}" ]; then
  ASR_PYTHON="$CONTRACT_ASR_PYTHON"
fi
VENV_TTS="$SCRIPT_DIR/${CONTRACT_TTS_ENV_DIR_NAME:-venv-tts311}"
ASR_PYTHON="${ASR_PYTHON:-$VENV_ASR/bin/python}"
TTS_PYTHON="${CONTRACT_TTS_PYTHON:-$VENV_TTS/bin/python}"

rotate_log() {
  local file="$1"
  if [ -f "$file" ]; then
    local size
    size="$(wc -c < "$file" 2>/dev/null || echo 0)"
    if [ "${size:-0}" -ge "$LOG_ROTATE_BYTES" ]; then
      mv -f "$file" "$file.1"
    fi
  fi
}

ensure_state_dirs() {
  if [ "$STATE_READY" -eq 1 ]; then
    return 0
  fi

  mkdir -p "$LOG_DIR" "$RUN_DIR"
  for file in "$LAUNCHER_LOG" "$TTS_LOG" "$ASR_LOG" "$ASR_TUNNEL_LOG" "$GUI_LOG"; do
    rotate_log "$file"
  done
  STATE_READY=1
}

log() {
  local level="$1"
  shift
  local timestamp
  ensure_state_dirs
  timestamp="$(date '+%Y-%m-%d %H:%M:%S')"
  printf '[%s] [%s] %s\n' "$timestamp" "$level" "$*" | tee -a "$LAUNCHER_LOG"
}

validate_runtime_contract

require_command() {
  local name="$1"
  if ! command -v "$name" >/dev/null 2>&1; then
    log ERROR "缺少命令: $name"
    exit 1
  fi
}

ensure_prereqs() {
  require_command curl
  require_command npm
  require_command setsid
  if [ "$ASR_REMOTE_ENABLED" = "1" ] && [ "$ASR_REMOTE_FALLBACK_TO_LOCAL" != "1" ]; then
    require_command ssh
  fi

  if [ ! -x "$ASR_PYTHON" ]; then
    log ERROR "未找到 ASR Python: $ASR_PYTHON"
    exit 1
  fi

  if [ "$ENABLE_TTS" = "1" ] && is_local_tts_service_url "$TTS_SERVICE_URL_EFFECTIVE" && [ ! -x "$TTS_PYTHON" ]; then
    log ERROR "未找到 TTS Python: $TTS_PYTHON"
    exit 1
  fi

  if [ ! -d "$GUI_DIR/node_modules" ]; then
    log ERROR "未找到 gui-client/node_modules，请先在仓库内安装前端依赖"
    exit 1
  fi
}

pid_is_alive() {
  local pid="$1"
  [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null
}

read_pid() {
  local file="$1"
  if [ -f "$file" ]; then
    tr -d '[:space:]' < "$file"
  fi
}

cleanup_stale_pid_file() {
  local file="$1"
  local pid
  pid="$(read_pid "$file")"
  if [ -n "$pid" ] && ! pid_is_alive "$pid"; then
    rm -f "$file"
  fi
}

cleanup_stale_pid_file "$TTS_PID_FILE"
cleanup_stale_pid_file "$ASR_PID_FILE"
cleanup_stale_pid_file "$GUI_PID_FILE"
cleanup_stale_pid_file "$ASR_TUNNEL_PID_FILE"

find_port_pids() {
  local port="$1"
  if command -v lsof >/dev/null 2>&1; then
    lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null || true
    return
  fi

  if command -v ss >/dev/null 2>&1; then
    ss -ltnp "sport = :$port" 2>/dev/null | awk -F 'pid=' 'NR > 1 && NF > 1 {split($2, a, ","); print a[1]}' | sort -u
  fi
}

release_port_if_owned() {
  local port="$1"
  local expected_file="$2"
  local expected_pid current_pids current_pid
  expected_pid="$(read_pid "$expected_file")"
  current_pids="$(find_port_pids "$port")"
  [ -z "$current_pids" ] && return 0

  while IFS= read -r current_pid; do
    [ -z "$current_pid" ] && continue
    if [ -n "$expected_pid" ] && [ "$current_pid" = "$expected_pid" ]; then
      log INFO "释放旧实例端口 $port (PID $current_pid)"
      kill_process_tree "$current_pid" "port-$port"
      continue
    fi

    log ERROR "端口 $port 被其他进程占用 (PID $current_pid)，为避免误杀已终止启动"
    exit 1
  done <<< "$current_pids"
}

http_ok() {
  local url="$1"
  curl -fsS --max-time 2 "$url" >/dev/null 2>&1
}

wait_for_http() {
  local url="$1"
  local timeout="$2"
  local start_ts now_ts
  start_ts="$(date +%s)"
  while true; do
    if http_ok "$url"; then
      return 0
    fi

    now_ts="$(date +%s)"
    if [ $((now_ts - start_ts)) -ge "$timeout" ]; then
      return 1
    fi
    sleep 1
  done
}

get_backend_status_field() {
  local field="$1"
  local payload
  payload="$(curl -fsS --max-time 2 "http://127.0.0.1:${HTTP_API_PORT}/api/status" 2>/dev/null || true)"
  "$SYSTEM_PYTHON" - <<PY
import json
raw = """$payload""".strip()
if not raw:
    print("")
else:
    try:
        value = json.loads(raw).get("$field", "")
        print("" if value is None else value)
    except Exception:
        print("")
PY
}

wait_for_tts_ready() {
  if [ "$SKIP_TTS_CHECK" = "1" ]; then
    return 0
  fi

  local url="${TTS_SERVICE_URL_EFFECTIVE}/api/health"
  local start_ts now_ts payload
  start_ts="$(date +%s)"
  while true; do
    payload="$(curl -fsS --max-time 2 "$url" 2>/dev/null || true)"
    if [ -n "$payload" ] && ! printf '%s' "$payload" | grep -Eq '"status"[[:space:]]*:[[:space:]]*"degraded"'; then
      return 0
    fi

    now_ts="$(date +%s)"
    if [ $((now_ts - start_ts)) -ge "$TTS_READY_TIMEOUT_SEC" ]; then
      return 1
    fi
    sleep 2
  done
}

kill_process_tree() {
  local pid="$1"
  local label="$2"
  local timeout="${3:-10}"
  local i

  if ! pid_is_alive "$pid"; then
    return 0
  fi

  log INFO "停止 $label (PID $pid)"
  kill -TERM "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true

  for ((i = 0; i < timeout; i++)); do
    if ! pid_is_alive "$pid"; then
      return 0
    fi
    sleep 1
  done

  log WARN "$label 未在 ${timeout}s 内退出，执行强制终止"
  kill -KILL "-$pid" 2>/dev/null || kill -KILL "$pid" 2>/dev/null || true
}

start_process() {
  local name="$1"
  local log_file="$2"
  local pid_file="$3"
  shift 3

  ensure_state_dirs
  nohup setsid "$@" >>"$log_file" 2>&1 < /dev/null &
  local pid=$!
  printf '%s\n' "$pid" > "$pid_file"
  sleep 1

  if ! pid_is_alive "$pid"; then
    log ERROR "$name 启动失败，请检查日志: $log_file"
    tail -n 40 "$log_file" 2>/dev/null || true
    return 1
  fi

  log INFO "$name 已启动 (PID $pid)"
  return 0
}

start_tts() {
  if [ "$ENABLE_TTS" != "1" ]; then
    log INFO "TTS 已禁用，跳过 TTS API 启动"
    rm -f "$TTS_PID_FILE"
    return 0
  fi
  if ! is_local_tts_service_url "$TTS_SERVICE_URL_EFFECTIVE"; then
    log INFO "检测到远端 TTS_SERVICE_URL=$TTS_SERVICE_URL_EFFECTIVE，跳过本地 TTS API 启动"
    rm -f "$TTS_PID_FILE"
    return 0
  fi
  : > "$TTS_LOG"
  start_process "TTS API" "$TTS_LOG" "$TTS_PID_FILE" env PYTHONUNBUFFERED=1 TTS_ATTN_MODE="${TTS_ATTN_MODE:-auto}" "$TTS_PYTHON" "$SCRIPT_DIR/tts_http_server.py" || return 1

  if ! wait_for_tts_ready; then
    log ERROR "TTS API 在 ${TTS_READY_TIMEOUT_SEC}s 内未就绪，请检查日志: $TTS_LOG"
    return 1
  fi
}

start_asr() {
  : > "$ASR_LOG"
  start_process "ASR API" "$ASR_LOG" "$ASR_PID_FILE" env PYTHONUNBUFFERED=1 ENABLE_TTS="$ENABLE_TTS" TTS_ENABLED="$TTS_ENABLED" TTS_SERVICE_URL="$TTS_SERVICE_URL_EFFECTIVE" "$ASR_PYTHON" "$SCRIPT_DIR/http_api_server.py" || return 1

  if ! wait_for_http "http://127.0.0.1:${HTTP_API_PORT}/api/health" "$ASR_READY_TIMEOUT_SEC"; then
    log ERROR "ASR API 在 ${ASR_READY_TIMEOUT_SEC}s 内未就绪，请检查日志: $ASR_LOG"
    return 1
  fi
}

start_asr_tunnel() {
  if [ "$ASR_REMOTE_ENABLED" != "1" ]; then
    rm -f "$ASR_TUNNEL_PID_FILE"
    return 0
  fi

  if [ "$ASR_REMOTE_TUNNEL_PORT" = "$HTTP_API_PORT" ]; then
    log ERROR "ASR_REMOTE_TUNNEL_PORT 不能与 HTTP_API_PORT 相同"
    return 1
  fi

  if ! command -v ssh >/dev/null 2>&1; then
    if [ "$ASR_REMOTE_FALLBACK_TO_LOCAL" = "1" ]; then
      log WARN "未找到 ssh，远端 ASR 回退到本地"
      ASR_REMOTE_ENABLED="0"
      export ASR_REMOTE_ENABLED
      rm -f "$ASR_TUNNEL_PID_FILE"
      return 0
    fi
    log ERROR "远端 ASR 模式需要 ssh 命令"
    return 1
  fi

  : > "$ASR_TUNNEL_LOG"
  local ssh_cmd=(
    ssh
    -o ExitOnForwardFailure=yes
    -o ServerAliveInterval=30
    -o ServerAliveCountMax=3
    -o TCPKeepAlive=yes
  )
  if [ -n "$ASR_REMOTE_SSH_PORT" ]; then
    ssh_cmd+=(-p "$ASR_REMOTE_SSH_PORT")
  fi
  ssh_cmd+=(
    -N
    -L "${ASR_REMOTE_TUNNEL_PORT}:${ASR_REMOTE_BIND_HOST}:${ASR_REMOTE_PORT}"
    "$ASR_REMOTE_SSH_HOST"
  )

  if ! start_process "ASR SSH Tunnel" "$ASR_TUNNEL_LOG" "$ASR_TUNNEL_PID_FILE" "${ssh_cmd[@]}"; then
    if [ "$ASR_REMOTE_FALLBACK_TO_LOCAL" = "1" ]; then
      log WARN "远端 ASR SSH 隧道启动失败，已回退到本地"
      ASR_REMOTE_ENABLED="0"
      export ASR_REMOTE_ENABLED
      rm -f "$ASR_TUNNEL_PID_FILE"
      return 0
    fi
    return 1
  fi

  if ! wait_for_http "${ASR_REMOTE_BASE_URL}/api/health" "$ASR_REMOTE_TIMEOUT_SEC"; then
    local tunnel_pid
    tunnel_pid="$(read_pid "$ASR_TUNNEL_PID_FILE")"
    [ -n "$tunnel_pid" ] && kill_process_tree "$tunnel_pid" "ASR SSH Tunnel"
    rm -f "$ASR_TUNNEL_PID_FILE"
    if [ "$ASR_REMOTE_FALLBACK_TO_LOCAL" = "1" ]; then
      log WARN "远端 ASR 隧道未在 ${ASR_REMOTE_TIMEOUT_SEC}s 内就绪，已回退到本地"
      ASR_REMOTE_ENABLED="0"
      export ASR_REMOTE_ENABLED
      return 0
    fi
    log ERROR "远端 ASR 隧道在 ${ASR_REMOTE_TIMEOUT_SEC}s 内未就绪，请检查日志: $ASR_TUNNEL_LOG"
    return 1
  fi
}

start_gui() {
  : > "$GUI_LOG"
  start_process "GUI Dev" "$GUI_LOG" "$GUI_PID_FILE" bash -lc "cd \"$GUI_DIR\" && CAPSWRITER_DEV_MANAGED=1 CAPSWRITER_DEV_SCRIPT=\"$SCRIPT_DIR/capswriter_dev.sh\" exec npm run dev" || return 1

  if ! wait_for_http "http://127.0.0.1:${VITE_DEV_PORT}" 30; then
    log ERROR "Vite Dev Server 在 30s 内未就绪，请检查日志: $GUI_LOG"
    return 1
  fi
}

status_line() {
  local name="$1"
  local pid_file="$2"
  local port="$3"
  local pid state
  pid="$(read_pid "$pid_file")"
  if [ -n "$pid" ] && pid_is_alive "$pid"; then
    state="running"
  else
    state="stopped"
    pid="-"
  fi
  printf '%-10s %-8s pid=%s port=%s\n' "$name" "$state" "$pid" "$port"
}

show_status() {
  local live_tts_enabled live_tts_remote display_tts_url
  echo "CapsWriter Dev 状态"
  live_tts_enabled="$(get_backend_status_field tts_enabled)"
  live_tts_remote="$(get_backend_status_field tts_remote_service)"
  if [ "$live_tts_enabled" = "False" ] || [ "$live_tts_enabled" = "false" ]; then
    printf '%-10s %-8s pid=%s port=%s\n' "TTS" "disabled" "-" "-"
  elif [ "$live_tts_remote" = "True" ] || [ "$live_tts_remote" = "true" ]; then
    display_tts_url="$TTS_SERVICE_URL_EFFECTIVE"
    if is_local_tts_service_url "$display_tts_url"; then
      display_tts_url="remote-configured"
    fi
    printf '%-10s %-8s pid=%s url=%s\n' "TTS" "remote" "-" "$display_tts_url"
  elif is_local_tts_service_url "$TTS_SERVICE_URL_EFFECTIVE"; then
    status_line "TTS" "$TTS_PID_FILE" "$TTS_API_PORT"
  else
    printf '%-10s %-8s pid=%s url=%s\n' "TTS" "remote" "-" "$TTS_SERVICE_URL_EFFECTIVE"
  fi
  status_line "ASR" "$ASR_PID_FILE" "$HTTP_API_PORT"
  if [ "$ASR_REMOTE_ENABLED" = "1" ]; then
    status_line "ASR-TUNNEL" "$ASR_TUNNEL_PID_FILE" "$ASR_REMOTE_TUNNEL_PORT"
  fi
  status_line "GUI" "$GUI_PID_FILE" "$VITE_DEV_PORT"
  if [ -f "$STARTED_AT_FILE" ]; then
    printf 'started_at=%s\n' "$(cat "$STARTED_AT_FILE")"
  fi
  echo "logs=$LOG_DIR"
}

show_logs() {
  local file
  for file in "$LAUNCHER_LOG" "$TTS_LOG" "$ASR_LOG" "$ASR_TUNNEL_LOG" "$GUI_LOG"; do
    echo "===== $(basename "$file") ====="
    tail -n 60 "$file" 2>/dev/null || echo "暂无日志"
    echo
  done
}

open_logs() {
  if command -v xdg-open >/dev/null 2>&1; then
    nohup xdg-open "$LOG_DIR" >/dev/null 2>&1 < /dev/null &
    echo "$LOG_DIR"
    return 0
  fi
  echo "$LOG_DIR"
}

stop_all() {
  local gui_pid asr_pid tts_pid tunnel_pid
  gui_pid="$(read_pid "$GUI_PID_FILE")"
  asr_pid="$(read_pid "$ASR_PID_FILE")"
  tts_pid="$(read_pid "$TTS_PID_FILE")"
  tunnel_pid="$(read_pid "$ASR_TUNNEL_PID_FILE")"

  [ -n "$gui_pid" ] && kill_process_tree "$gui_pid" "GUI Dev"
  [ -n "$asr_pid" ] && kill_process_tree "$asr_pid" "ASR API"
  [ -n "$tts_pid" ] && kill_process_tree "$tts_pid" "TTS API"
  [ -n "$tunnel_pid" ] && kill_process_tree "$tunnel_pid" "ASR SSH Tunnel"

  rm -f "$GUI_PID_FILE" "$ASR_PID_FILE" "$TTS_PID_FILE" "$ASR_TUNNEL_PID_FILE" "$STARTED_AT_FILE"
}

start_all() {
  ensure_state_dirs
  ensure_prereqs
  log INFO "启动请求: ports(asr=$HTTP_API_PORT tts=$TTS_API_PORT gui=$VITE_DEV_PORT) enable_tts=$ENABLE_TTS tts_service_url=$TTS_SERVICE_URL_EFFECTIVE tts_device=$TTS_DEVICE asr_python=$ASR_PYTHON asr_device=$ASR_DEVICE_EFFECTIVE asr_remote_enabled=$ASR_REMOTE_ENABLED asr_remote_base_url=$ASR_REMOTE_BASE_URL"

  if [ -f "$GUI_PID_FILE" ] || [ -f "$ASR_PID_FILE" ] || [ -f "$TTS_PID_FILE" ]; then
    log INFO "检测到已有实例，执行重启"
    stop_all
    sleep 1
  fi

  if [ "$ENABLE_TTS" = "1" ] && is_local_tts_service_url "$TTS_SERVICE_URL_EFFECTIVE"; then
    release_port_if_owned "$TTS_API_PORT" "$TTS_PID_FILE"
  fi
  if [ "$ASR_REMOTE_ENABLED" = "1" ]; then
    release_port_if_owned "$ASR_REMOTE_TUNNEL_PORT" "$ASR_TUNNEL_PID_FILE"
  fi
  release_port_if_owned "$HTTP_API_PORT" "$ASR_PID_FILE"
  release_port_if_owned "$VITE_DEV_PORT" "$GUI_PID_FILE"

  start_asr_tunnel || { stop_all; exit 1; }
  start_tts || { stop_all; exit 1; }
  start_asr || { stop_all; exit 1; }
  start_gui || { stop_all; exit 1; }

  date '+%Y-%m-%d %H:%M:%S' > "$STARTED_AT_FILE"
  log INFO "启动完成"
  echo "CapsWriter Dev 已在后台运行"
  echo "状态: $0 status"
  echo "日志: $0 logs"
  echo "日志目录: $LOG_DIR"
}

case "${1:-start}" in
  start)
    start_all
    ;;
  stop)
    stop_all
    ensure_state_dirs
    log INFO "已停止"
    ;;
  restart)
    stop_all
    sleep 1
    start_all
    ;;
  status)
    show_status
    ;;
  logs)
    show_logs
    ;;
  open-logs)
    open_logs
    ;;
  *)
    cat <<'EOF'
用法:
  ./capswriter_dev.sh start
  ./capswriter_dev.sh stop
  ./capswriter_dev.sh restart
  ./capswriter_dev.sh status
  ./capswriter_dev.sh logs
  ./capswriter_dev.sh open-logs
EOF
    exit 1
    ;;
esac
