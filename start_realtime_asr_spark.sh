#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd)"
CAPSWRITER_REALTIME_UNIT="capswriter-realtime-asr"
CAPSWRITER_REALTIME_LOG_FILE="${CAPSWRITER_REALTIME_LOG_FILE:-/tmp/capswriter-realtime-asr.log}"
ASR_REALTIME_PORT="${ASR_REALTIME_PORT:-8003}"
VLLM_SOURCE_DIR="${VLLM_SOURCE_DIR:-/home/ai/src/vllm-pascal-uaysk}"
QWEN_ASR_MODEL="${QWEN_ASR_MODEL:-$SCRIPT_DIR/models/Qwen3-ASR-1.7B}"
RUN_COMMAND="${1:-start}"

print_usage() {
  echo "用法: $0 [start|stop|restart|status|logs|foreground]"
  echo "无参数等价于 start"
}

is_unit_active() {
  systemctl --user is-active --quiet "$CAPSWRITER_REALTIME_UNIT"
}

print_port_conflict() {
  local listeners
  listeners="$(ss -ltnp 2>/dev/null | awk -v port=":${ASR_REALTIME_PORT}" '$1 == "LISTEN" && $4 ~ port "$" { print $0 }' )"
  if [ -n "$listeners" ]; then
    echo "错误: 端口 ${ASR_REALTIME_PORT} 已被占用"
    echo "$listeners"
    echo "请先确认上方进程，必要时手动停止占用该端口的服务后重试。"
    return 0
  fi
  return 1
}

run_realtime_foreground() {
  cd "$SCRIPT_DIR"

  export ASR_REALTIME_HOST="${ASR_REALTIME_HOST:-0.0.0.0}"
  export ASR_REALTIME_PORT="${ASR_REALTIME_PORT}"
  export ASR_REALTIME_IDLE_TIMEOUT_SEC="${ASR_REALTIME_IDLE_TIMEOUT_SEC:-900}"
  export QWEN_ASR_STREAM_CHUNK_SIZE_SEC="${QWEN_ASR_STREAM_CHUNK_SIZE_SEC:-1.5}"
  export QWEN_ASR_STREAM_UNFIXED_CHUNK_NUM="${QWEN_ASR_STREAM_UNFIXED_CHUNK_NUM:-4}"
  export QWEN_ASR_STREAM_UNFIXED_TOKEN_NUM="${QWEN_ASR_STREAM_UNFIXED_TOKEN_NUM:-32}"
  export ASR_REALTIME_PARTIAL_INTERVAL_SEC="${ASR_REALTIME_PARTIAL_INTERVAL_SEC:-1.5}"
  export ASR_REALTIME_MIN_PARTIAL_AUDIO_SEC="${ASR_REALTIME_MIN_PARTIAL_AUDIO_SEC:-3.0}"
  export ASR_REALTIME_ROLLING_WINDOW_SEC="${ASR_REALTIME_ROLLING_WINDOW_SEC:-18}"
  export ASR_REALTIME_MAX_SEGMENT_SEC="${ASR_REALTIME_MAX_SEGMENT_SEC:-20}"
  export ASR_REALTIME_FINAL_FULL_TRANSCRIBE_MAX_SEC="${ASR_REALTIME_FINAL_FULL_TRANSCRIBE_MAX_SEC:-25}"
  export ASR_REALTIME_FINISH_PARTIAL_WAIT_SEC="${ASR_REALTIME_FINISH_PARTIAL_WAIT_SEC:-1.0}"
  export ASR_REALTIME_STABLE_CONFIRMATIONS="${ASR_REALTIME_STABLE_CONFIRMATIONS:-2}"
  export ASR_REALTIME_AUTO_FINAL_ON_SILENCE="${ASR_REALTIME_AUTO_FINAL_ON_SILENCE:-0}"
  export ASR_REALTIME_SEND_LOADING="${ASR_REALTIME_SEND_LOADING:-0}"
  export QWEN_ASR_VLLM_MAX_NEW_TOKENS="${QWEN_ASR_VLLM_MAX_NEW_TOKENS:-256}"
  export QWEN_ASR_VLLM_GPU_MEMORY_UTILIZATION="${QWEN_ASR_VLLM_GPU_MEMORY_UTILIZATION:-0.45}"
  export QWEN_ASR_VLLM_MAX_MODEL_LEN="${QWEN_ASR_VLLM_MAX_MODEL_LEN:-4096}"
  export QWEN_ASR_VLLM_MAX_NUM_SEQS="${QWEN_ASR_VLLM_MAX_NUM_SEQS:-1}"
  export QWEN_ASR_MAX_INFERENCE_BATCH_SIZE="${QWEN_ASR_MAX_INFERENCE_BATCH_SIZE:-1}"
  export QWEN_ASR_RUNTIME="${QWEN_ASR_RUNTIME:-transformers}"
  export QWEN_ASR_VLLM_ARCHITECTURE="${QWEN_ASR_VLLM_ARCHITECTURE:-Qwen3ASRForConditionalGeneration}"
  export QWEN_ASR_MODEL
  export OTEL_SDK_DISABLED="${OTEL_SDK_DISABLED:-true}"
  export CUDA_VISIBLE_DEVICES="${CUDA_VISIBLE_DEVICES:-2}"
  export VLLM_TARGET_DEVICE="${VLLM_TARGET_DEVICE:-cuda}"
  export VLLM_USE_MODELSCOPE="${VLLM_USE_MODELSCOPE:-false}"
  export VLLM_WORKER_MULTIPROC_METHOD="${VLLM_WORKER_MULTIPROC_METHOD:-spawn}"
  export PYTHONPATH="${PYTHONPATH:+$PYTHONPATH:}$VLLM_SOURCE_DIR"
  export OLLAMA_MODELS="$SCRIPT_DIR/models/ollama"
  if [ -x "/usr/local/cuda-13.0/bin/ptxas" ]; then
    export TRITON_PTXAS_PATH="${TRITON_PTXAS_PATH:-/usr/local/cuda-13.0/bin/ptxas}"
  fi

  ASR_PYTHON="${ASR_PYTHON:-/home/ai/vllm-p40-nightly-test/bin/python}"

  echo "正在启动实时 ASR WebSocket 服务..."
  echo "Realtime 端点: ws://${ASR_REALTIME_HOST}:${ASR_REALTIME_PORT}/api/asr/realtime"
  echo "Realtime 空闲卸载: ${ASR_REALTIME_IDLE_TIMEOUT_SEC}s"
  echo "Realtime chunk: ${QWEN_ASR_STREAM_CHUNK_SIZE_SEC}s"
  echo "Realtime partial interval: ${ASR_REALTIME_PARTIAL_INTERVAL_SEC}s"
  echo "Realtime min partial audio: ${ASR_REALTIME_MIN_PARTIAL_AUDIO_SEC}s"
  echo "Realtime rolling window: ${ASR_REALTIME_ROLLING_WINDOW_SEC}s"
  echo "Realtime max segment: ${ASR_REALTIME_MAX_SEGMENT_SEC}s"
  echo "Realtime final full transcribe max: ${ASR_REALTIME_FINAL_FULL_TRANSCRIBE_MAX_SEC}s"
  echo "Realtime finish partial wait: ${ASR_REALTIME_FINISH_PARTIAL_WAIT_SEC}s"
  echo "Realtime auto final on silence: ${ASR_REALTIME_AUTO_FINAL_ON_SILENCE}"
  echo "Realtime send loading event: ${ASR_REALTIME_SEND_LOADING}"
  echo "Realtime unfixed chunks: ${QWEN_ASR_STREAM_UNFIXED_CHUNK_NUM}"
  echo "Realtime unfixed tokens: ${QWEN_ASR_STREAM_UNFIXED_TOKEN_NUM}"
  echo "Realtime max new tokens: ${QWEN_ASR_VLLM_MAX_NEW_TOKENS}"
  echo "Realtime gpu memory utilization: ${QWEN_ASR_VLLM_GPU_MEMORY_UTILIZATION}"
  echo "Realtime max model len: ${QWEN_ASR_VLLM_MAX_MODEL_LEN}"
  echo "Realtime max num seqs: ${QWEN_ASR_VLLM_MAX_NUM_SEQS}"
  echo "Realtime runtime: ${QWEN_ASR_RUNTIME}"
  echo "Realtime architecture: ${QWEN_ASR_VLLM_ARCHITECTURE}"
  echo "ASR Python: $ASR_PYTHON"
  echo "vLLM source: $VLLM_SOURCE_DIR"
  if [ -n "${TRITON_PTXAS_PATH:-}" ]; then
    echo "Triton ptxas: $TRITON_PTXAS_PATH"
  fi
  echo ""
  exec "$ASR_PYTHON" realtime_asr_server.py
}

start_realtime() {
  if is_unit_active; then
    echo "Realtime ASR 已在运行（unit: $CAPSWRITER_REALTIME_UNIT）"
    return 0
  fi

  if ! command -v systemd-run >/dev/null 2>&1; then
    echo "错误: systemd-run 不可用，无法后台启动服务"
    exit 1
  fi

  if print_port_conflict; then
    exit 1
  fi

  mkdir -p "$(dirname -- "$CAPSWRITER_REALTIME_LOG_FILE")"
  echo "正在启动实时 ASR 服务（systemd --user）..."
  echo "日志: $CAPSWRITER_REALTIME_LOG_FILE"
  echo "端口: $ASR_REALTIME_PORT"
  systemd-run --user \
    --unit="$CAPSWRITER_REALTIME_UNIT" \
    --collect \
    --same-dir \
    --setenv=ASR_REALTIME_HOST="${ASR_REALTIME_HOST:-0.0.0.0}" \
    --setenv=ASR_REALTIME_PORT="${ASR_REALTIME_PORT}" \
    --setenv=ASR_REALTIME_IDLE_TIMEOUT_SEC="${ASR_REALTIME_IDLE_TIMEOUT_SEC:-900}" \
    --setenv=QWEN_ASR_STREAM_CHUNK_SIZE_SEC="${QWEN_ASR_STREAM_CHUNK_SIZE_SEC:-1.5}" \
    --setenv=QWEN_ASR_STREAM_UNFIXED_CHUNK_NUM="${QWEN_ASR_STREAM_UNFIXED_CHUNK_NUM:-4}" \
    --setenv=QWEN_ASR_STREAM_UNFIXED_TOKEN_NUM="${QWEN_ASR_STREAM_UNFIXED_TOKEN_NUM:-32}" \
    --setenv=ASR_REALTIME_PARTIAL_INTERVAL_SEC="${ASR_REALTIME_PARTIAL_INTERVAL_SEC:-1.5}" \
    --setenv=ASR_REALTIME_MIN_PARTIAL_AUDIO_SEC="${ASR_REALTIME_MIN_PARTIAL_AUDIO_SEC:-3.0}" \
    --setenv=ASR_REALTIME_ROLLING_WINDOW_SEC="${ASR_REALTIME_ROLLING_WINDOW_SEC:-18}" \
    --setenv=ASR_REALTIME_MAX_SEGMENT_SEC="${ASR_REALTIME_MAX_SEGMENT_SEC:-20}" \
    --setenv=ASR_REALTIME_FINAL_FULL_TRANSCRIBE_MAX_SEC="${ASR_REALTIME_FINAL_FULL_TRANSCRIBE_MAX_SEC:-25}" \
    --setenv=ASR_REALTIME_FINISH_PARTIAL_WAIT_SEC="${ASR_REALTIME_FINISH_PARTIAL_WAIT_SEC:-1.0}" \
    --setenv=ASR_REALTIME_STABLE_CONFIRMATIONS="${ASR_REALTIME_STABLE_CONFIRMATIONS:-2}" \
    --setenv=ASR_REALTIME_AUTO_FINAL_ON_SILENCE="${ASR_REALTIME_AUTO_FINAL_ON_SILENCE:-0}" \
    --setenv=ASR_REALTIME_SEND_LOADING="${ASR_REALTIME_SEND_LOADING:-0}" \
    --setenv=QWEN_ASR_VLLM_MAX_NEW_TOKENS="${QWEN_ASR_VLLM_MAX_NEW_TOKENS:-256}" \
    --setenv=QWEN_ASR_VLLM_GPU_MEMORY_UTILIZATION="${QWEN_ASR_VLLM_GPU_MEMORY_UTILIZATION:-0.45}" \
    --setenv=QWEN_ASR_VLLM_MAX_MODEL_LEN="${QWEN_ASR_VLLM_MAX_MODEL_LEN:-4096}" \
    --setenv=QWEN_ASR_VLLM_MAX_NUM_SEQS="${QWEN_ASR_VLLM_MAX_NUM_SEQS:-1}" \
    --setenv=QWEN_ASR_MAX_INFERENCE_BATCH_SIZE="${QWEN_ASR_MAX_INFERENCE_BATCH_SIZE:-1}" \
    --setenv=QWEN_ASR_RUNTIME="${QWEN_ASR_RUNTIME:-transformers}" \
    --setenv=QWEN_ASR_VLLM_ARCHITECTURE="${QWEN_ASR_VLLM_ARCHITECTURE:-Qwen3ASRForConditionalGeneration}" \
    --setenv=CUDA_VISIBLE_DEVICES="${CUDA_VISIBLE_DEVICES:-2}" \
    --setenv=QWEN_ASR_MODEL="${QWEN_ASR_MODEL}" \
    --setenv=ASR_PYTHON="${ASR_PYTHON:-/home/ai/vllm-p40-nightly-test/bin/python}" \
    --setenv=VLLM_SOURCE_DIR="${VLLM_SOURCE_DIR}" \
    --property="StandardOutput=append:$CAPSWRITER_REALTIME_LOG_FILE" \
    --property="StandardError=append:$CAPSWRITER_REALTIME_LOG_FILE" \
    "$SCRIPT_DIR/start_realtime_asr_spark.sh" foreground
}

stop_realtime() {
  if ! systemctl --user list-units --all --full --no-legend "$CAPSWRITER_REALTIME_UNIT" >/dev/null 2>&1; then
    echo "未找到 unit: $CAPSWRITER_REALTIME_UNIT"
    return 0
  fi

  if is_unit_active; then
    echo "正在停止 Realtime ASR 服务..."
    systemctl --user stop "$CAPSWRITER_REALTIME_UNIT" >/dev/null
    systemctl --user wait "$CAPSWRITER_REALTIME_UNIT" --no-block >/dev/null 2>&1 || true
    echo "已停止"
    return 0
  fi

  echo "Realtime ASR 未运行。"
}

status_realtime() {
  systemctl --user status "$CAPSWRITER_REALTIME_UNIT" --no-pager || true
}

logs_realtime() {
  journalctl --user-unit="$CAPSWRITER_REALTIME_UNIT" --no-pager -f
}

case "$RUN_COMMAND" in
  start)
    start_realtime
    ;;
  restart)
    stop_realtime
    start_realtime
    ;;
  stop)
    stop_realtime
    ;;
  status)
    status_realtime
    ;;
  logs)
    logs_realtime
    ;;
  foreground)
    run_realtime_foreground
    ;;
  *)
    print_usage
    exit 1
    ;;
esac
