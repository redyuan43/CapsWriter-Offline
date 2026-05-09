#!/bin/bash
# Jetson Orin / aarch64: 安装 Qwen3-ASR 运行环境（GPU-only）

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if ! command -v python3 >/dev/null 2>&1; then
  echo "错误: 未找到 python3"
  exit 1
fi

if ! command -v curl >/dev/null 2>&1; then
  echo "错误: 未找到 curl"
  exit 1
fi

if ! command -v tar >/dev/null 2>&1; then
  echo "错误: 未找到 tar"
  exit 1
fi

VENV_DIR="${VENV_DIR:-$SCRIPT_DIR/venv-asr}"
PY_BIN="$VENV_DIR/bin/python"
PIP_BIN="$VENV_DIR/bin/pip"

TORCH_WHEEL_URL="${JETSON_TORCH_WHEEL_URL:-https://developer.download.nvidia.com/compute/redist/jp/v61/pytorch/torch-2.5.0a0+872d972e41.nv24.08.17622132-cp310-cp310-linux_aarch64.whl}"
CUSPARSELT_URL="${JETSON_CUSPARSELT_URL:-https://developer.download.nvidia.com/compute/cusparselt/redist/libcusparse_lt/linux-sbsa/libcusparse_lt-linux-sbsa-0.8.1.1_cuda12-archive.tar.xz}"

TMP_REQ="$(mktemp)"
TMP_DIR="$(mktemp -d)"
trap 'rm -f "$TMP_REQ"; rm -rf "$TMP_DIR"' EXIT

echo "[1/7] 创建/检查虚拟环境: $VENV_DIR"
if [ ! -d "$VENV_DIR" ]; then
  python3 -m venv "$VENV_DIR"
fi

if [ ! -x "$PY_BIN" ]; then
  echo "错误: 虚拟环境 Python 不可执行: $PY_BIN"
  exit 1
fi

echo "[2/7] 升级 pip/setuptools/wheel"
"$PIP_BIN" install -U pip setuptools wheel

echo "[3/7] 安装 cuSPARSELt 到 /usr/local/cuda (需要 sudo)"
cd "$TMP_DIR"
curl -L -o cusparselt.tar.xz "$CUSPARSELT_URL"
tar -xf cusparselt.tar.xz
CUSPARSELT_ROOT="$(find . -maxdepth 1 -type d -name 'libcusparse_lt-*' | head -n 1)"
if [ -z "$CUSPARSELT_ROOT" ]; then
  echo "错误: 未找到 cuSPARSELt 解压目录"
  exit 1
fi
sudo cp -a "$CUSPARSELT_ROOT/include/." /usr/local/cuda/include/
sudo cp -a "$CUSPARSELT_ROOT/lib/." /usr/local/cuda/lib64/
sudo ldconfig
cd "$SCRIPT_DIR"

echo "[4/7] 安装 Jetson CUDA 版 torch"
"$PIP_BIN" install --force-reinstall "$TORCH_WHEEL_URL"

echo "[5/7] 安装 requirements-asr (跳过 torch，避免被 CPU wheel 覆盖)"
grep -vE '^torch([<>=].*)?$' "$SCRIPT_DIR/requirements-asr.txt" > "$TMP_REQ"
"$PIP_BIN" install -r "$TMP_REQ"

echo "[6/7] CUDA 可用性校验"
"$PY_BIN" - <<'PY'
import sys
import torch
print('torch=', torch.__version__)
print('cuda_version=', torch.version.cuda)
print('cuda_available=', torch.cuda.is_available())
print('cuda_device_count=', torch.cuda.device_count())
if torch.cuda.is_available() and torch.cuda.device_count() > 0:
    print('gpu0=', torch.cuda.get_device_name(0))
    sys.exit(0)
print('FATAL: CUDA 不可用，停止')
sys.exit(2)
PY

echo "[7/7] 完成"
echo "下一步建议:"
echo "  1) 下载模型: $PY_BIN ops/tools/download_qwen3_model.py"
echo "  2) 启动 ASR: PYTORCH_CUDA_ALLOC_CONF='backend:cudaMallocAsync,expandable_segments:True,max_split_size_mb:128' QWEN_ASR_MODEL='$SCRIPT_DIR/models/Qwen3-ASR-0.6B' HTTP_API_PORT=8001 $PY_BIN http_api_server.py"
