#!/bin/bash
# 后台启动/停止 CapsWriter-Offline（先服务端，后客户端）

set -u

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT_DIR" || exit 1

if [ -f "$ROOT_DIR/runtime.env" ]; then
    # shellcheck disable=SC1091
    source "$ROOT_DIR/runtime.env"
fi

RUNTIME_DIR="$ROOT_DIR/.runtime"
LOG_DIR="$ROOT_DIR/.logs"
SERVER_PID_FILE="$RUNTIME_DIR/server.pid"
CLIENT_LAUNCHER_PID_FILE="$RUNTIME_DIR/client-launcher.pid"
SERVER_LOG="$LOG_DIR/server.log"
CLIENT_LOG="$LOG_DIR/client.log"
WAIT_TIMEOUT=180

mkdir -p "$RUNTIME_DIR" "$LOG_DIR"


print_usage() {
    cat <<'EOF'
用法:
  ./run_background.sh start      # 后台启动（先服务端，待完全加载后再启动客户端）
  ./run_background.sh stop       # 停止服务端和客户端
  ./run_background.sh restart    # 重启
  ./run_background.sh status     # 查看运行状态
  ./run_background.sh logs       # 查看最近日志
EOF
}


is_pid_alive() {
    local pid="$1"
    kill -0 "$pid" 2>/dev/null
}


server_is_ready() {
    grep -q "HTTP API 服务已就绪" "$SERVER_LOG" 2>/dev/null
}


server_running() {
    pgrep -af "http_api_server.py" >/dev/null 2>&1
}


client_running() {
    pgrep -af "core_client.py" >/dev/null 2>&1
}


ensure_venv() {
    local server_python="${CONTRACT_ASR_PYTHON:-$ROOT_DIR/amd_asr/bin/python}"
    if [ ! -x "$server_python" ]; then
        echo "错误: 未找到当前运行契约指定的 ASR Python: $server_python"
        exit 1
    fi
}


start_server() {
    if server_running; then
        echo "服务端已在运行:"
        pgrep -af "http_api_server.py"
        return 0
    fi

    echo "启动服务端（后台）..."
    : > "$SERVER_LOG"
    local server_python="${CONTRACT_ASR_PYTHON:-$ROOT_DIR/amd_asr/bin/python}"
    nohup env PYTHONUNBUFFERED=1 "$server_python" "$ROOT_DIR/http_api_server.py" \
        >>"$SERVER_LOG" 2>&1 < /dev/null &
    local server_pid=$!
    echo "$server_pid" > "$SERVER_PID_FILE"
    disown "$server_pid" 2>/dev/null || true

    echo "等待服务端完全加载（最多 ${WAIT_TIMEOUT}s）..."
    local i
    for ((i = 1; i <= WAIT_TIMEOUT; i++)); do
        if server_is_ready; then
            echo "服务端已就绪。"
            return 0
        fi
        if ! is_pid_alive "$server_pid"; then
            echo "错误: 服务端进程提前退出，日志如下："
            tail -n 80 "$SERVER_LOG"
            return 1
        fi
        sleep 1
    done

    echo "错误: 服务端在 ${WAIT_TIMEOUT}s 内未完成加载。"
    echo "请检查日志: $SERVER_LOG"
    return 1
}


start_client() {
    if client_running; then
        echo "客户端已在运行:"
        pgrep -af "core_client.py"
        return 0
    fi

    local -a cmd
    if [ "$EUID" -eq 0 ]; then
        cmd=(./start_client_systemd.sh)
    else
        if ! sudo -n true 2>/dev/null; then
            echo "需要 sudo 权限启动客户端，正在请求密码..."
            sudo -v || return 1
        fi
        cmd=(sudo -n ./start_client_systemd.sh)
    fi

    echo "启动客户端（后台）..."
    : > "$CLIENT_LOG"
    nohup "${cmd[@]}" >>"$CLIENT_LOG" 2>&1 < /dev/null &
    local launcher_pid=$!
    echo "$launcher_pid" > "$CLIENT_LAUNCHER_PID_FILE"
    disown "$launcher_pid" 2>/dev/null || true

    sleep 2
    if client_running; then
        echo "客户端已启动。"
        return 0
    fi

    echo "警告: 未检测到 core_client.py，可能启动失败。日志如下："
    tail -n 80 "$CLIENT_LOG"
    return 1
}


stop_server() {
    echo "停止服务端..."
    if [ -f "$SERVER_PID_FILE" ]; then
        local pid
        pid="$(cat "$SERVER_PID_FILE" 2>/dev/null || true)"
        if [ -n "$pid" ] && is_pid_alive "$pid"; then
            kill "$pid" 2>/dev/null || true
            sleep 1
            is_pid_alive "$pid" && kill -9 "$pid" 2>/dev/null || true
        fi
        rm -f "$SERVER_PID_FILE"
    fi
    pkill -f "http_api_server.py" 2>/dev/null || true
}


stop_client() {
    echo "停止客户端..."
    if [ "$EUID" -eq 0 ]; then
        pkill -f "core_client.py" 2>/dev/null || true
        pkill -f "start_client_systemd.sh" 2>/dev/null || true
    else
        if ! sudo -n pkill -f "core_client.py" 2>/dev/null; then
            echo "需要 sudo 权限停止客户端，正在请求密码..."
            sudo pkill -f "core_client.py" 2>/dev/null || true
        fi
        sudo -n pkill -f "start_client_systemd.sh" 2>/dev/null || true
    fi
    rm -f "$CLIENT_LAUNCHER_PID_FILE"
}


show_status() {
    echo "===== 服务端进程 ====="
    pgrep -af "http_api_server.py" || echo "无"
    echo
    echo "===== 客户端进程 ====="
    pgrep -af "core_client.py" || echo "无"
    echo
    echo "===== 8001 端口监听 ====="
    if command -v rg >/dev/null 2>&1; then
        ss -ltn | rg ":8001" || echo "未监听"
    else
        ss -ltn | grep ":8001" || echo "未监听"
    fi
    echo
    echo "日志文件:"
    echo "  服务端: $SERVER_LOG"
    echo "  客户端: $CLIENT_LOG"
}


show_logs() {
    echo "===== 服务端日志（最近 60 行）====="
    tail -n 60 "$SERVER_LOG" 2>/dev/null || echo "暂无服务端日志"
    echo
    echo "===== 客户端日志（最近 60 行）====="
    tail -n 60 "$CLIENT_LOG" 2>/dev/null || echo "暂无客户端日志"
}


start_all() {
    ensure_venv
    start_server || return 1
    start_client || return 1
    echo
    echo "已在后台运行。关闭当前 terminal 不会中断。"
    show_status
}


case "${1:-start}" in
    start)
        start_all
        ;;
    stop)
        stop_client
        stop_server
        echo "已停止。"
        ;;
    restart)
        stop_client
        stop_server
        sleep 1
        start_all
        ;;
    status)
        show_status
        ;;
    logs)
        show_logs
        ;;
    *)
        print_usage
        exit 1
        ;;
esac
