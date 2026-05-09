#!/bin/bash
# CapsWriter-Offline 客户端启动脚本 (systemd-run 版本)
# 使用 systemd-run 在用户会话上下文中运行，同时保持键盘监听的必要权限

cd "$(dirname "$0")"
RUNTIME_CONTRACT_FILE="${CAPS_RUNTIME_CONTRACT:-$(pwd)/runtime.env}"
CAPS_SKIP_RUNTIME_CONTRACT="${CAPS_SKIP_RUNTIME_CONTRACT:-0}"

normalize_bool_01() {
    local raw="${1-}"
    raw="$(printf '%s' "$raw" | tr '[:upper:]' '[:lower:]')"
    case "$raw" in
        1|true|yes|on) printf '1' ;;
        *) printf '0' ;;
    esac
}

load_runtime_contract() {
    if [ "$(normalize_bool_01 "$CAPS_SKIP_RUNTIME_CONTRACT")" = "1" ]; then
        return 0
    fi
    if [ -f "$RUNTIME_CONTRACT_FILE" ]; then
        # shellcheck disable=SC1090
        source "$RUNTIME_CONTRACT_FILE"
    fi
}

load_runtime_contract

CFG_PYTHON="${CONTRACT_ASR_PYTHON:-$(pwd)/amd_asr/bin/python}"
if [ ! -x "$CFG_PYTHON" ]; then
    if command -v python3 >/dev/null 2>&1; then
        CFG_PYTHON="python3"
    elif command -v python >/dev/null 2>&1; then
        CFG_PYTHON="python"
    else
        echo "错误: 找不到可用的 Python 解释器"
        exit 1
    fi
fi

# 检查 systemd-run 是否可用
if ! command -v systemd-run &> /dev/null; then
    echo "错误: systemd-run 命令不可用"
    echo "您的系统可能未使用 systemd 或版本过旧"
    echo "请使用标准的 start_client.sh 脚本"
    exit 1
fi

# 读取键盘监听后端配置
BACKEND=$("$CFG_PYTHON" - <<'PY'
from config import ClientConfig as Config
print(getattr(Config, "keyboard_backend", "auto"))
PY
)

# 检查是否为 root（keyboard 后端需要 root）
if [ "$EUID" -ne 0 ]; then
    if [ "$BACKEND" = "keyboard" ]; then
        echo "错误: keyboard 后端需要 root 权限"
        echo "请使用: sudo ./start_client_systemd.sh"
        echo "或在 config.py 中设置 keyboard_backend = 'pynput'"
        exit 1
    fi
fi

# 获取原始用户信息
if [ -n "$SUDO_USER" ]; then
    REAL_USER="$SUDO_USER"
    REAL_UID="$SUDO_UID"
    REAL_GID="$SUDO_GID"
else
    REAL_USER="$USER"
    REAL_UID=$(id -u)
    REAL_GID=$(id -g)
fi

echo "正在启动 CapsWriter-Offline 客户端 (systemd-run 模式)..."
echo "用户: $REAL_USER (UID: $REAL_UID)"
echo ""

# 获取虚拟环境的 Python 路径
VENV_PYTHON="$CFG_PYTHON"
CLIENT_SCRIPT="$(pwd)/core_client.py"
RUNTIME_DIR="/run/user/$REAL_UID"

# 使用 systemd-run 设置用户会话环境
# 注意：保持 root 权限以支持 keyboard 后端，但通过环境变量访问用户音频会话
# --scope: 创建临时作用域单元（不是服务）
# --setenv: 设置环境变量以访问用户的 PipeWire/PulseAudio
exec systemd-run \
    --scope \
    --setenv=XDG_RUNTIME_DIR="$RUNTIME_DIR" \
    --setenv=DBUS_SESSION_BUS_ADDRESS="unix:path=$RUNTIME_DIR/bus" \
    --setenv=PIPEWIRE_RUNTIME_DIR="$RUNTIME_DIR" \
    --setenv=PIPEWIRE_REMOTE="$RUNTIME_DIR/pipewire-0" \
    --setenv=PULSE_RUNTIME_PATH="$RUNTIME_DIR/pulse" \
    --setenv=PULSE_SERVER="unix:$RUNTIME_DIR/pulse/native" \
    --setenv=PULSE_COOKIE="$(eval echo ~$REAL_USER)/.config/pulse/cookie" \
    --setenv=HOME="$(eval echo ~$REAL_USER)" \
    -- "$VENV_PYTHON" "$CLIENT_SCRIPT"
