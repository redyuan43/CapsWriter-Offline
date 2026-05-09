import gc
import os
import sys
import threading
import time
from typing import Any, Dict

from config import ASRConfig

from backend.asr.qwen_adapter import create_qwen3_recognizer
from backend.shared.console import console
from backend.shared.system import empty_current_working_set


recognizer = None
recognizer_ready = False
recognizer_lock = threading.Lock()
ASR_TIMING_LOG_ENABLED = os.getenv("ASR_TIMING_LOG", "1").strip().lower() not in ("0", "false", "no", "off")


def disable_jieba_debug() -> None:
    import jieba
    import logging

    jieba.setLogLevel(logging.INFO)


def log_asr_timing(message: str) -> None:
    if ASR_TIMING_LOG_ENABLED:
        console.print(message)


def init_recognizer_sync() -> Dict[str, object]:
    global recognizer, recognizer_ready

    with console.status("载入模块中…", spinner="bouncingBall", spinner_style="yellow"):
        disable_jieba_debug()
    console.print("[green4]模块加载完成", end="\n\n")

    console.print("[yellow]语音模型载入中", end="\r")
    t1 = time.time()

    recognizer = create_qwen3_recognizer(
        model_name=ASRConfig.qwen_model,
        device=ASRConfig.qwen_device,
        language=ASRConfig.qwen_language,
    )
    console.print(f"[green4]Qwen3-ASR 模型载入完成 ({ASRConfig.qwen_model})", end="\n\n")
    actual_device = getattr(recognizer, "actual_device", "unknown")
    gpu_name = getattr(recognizer, "gpu_name", "")
    load_dtype = getattr(recognizer, "load_dtype", "unknown")
    if str(actual_device).startswith("cuda"):
        console.print(f"[green4]ASR 推理设备：{actual_device} ({gpu_name or 'GPU'}) / dtype={load_dtype}", end="\n\n")
    else:
        fallback = "（CUDA 请求已回退）" if getattr(recognizer, "cuda_fallback", False) else ""
        console.print(f"[yellow]ASR 推理设备：{actual_device}{fallback} / dtype={load_dtype}", end="\n\n")

    console.print(f"模型加载耗时 {time.time() - t1 :.2f}s", end="\n\n")
    recognizer_ready = True

    if sys.platform == "win32":
        empty_current_working_set()

    return {"loaded": True}


def unload_recognizer_sync() -> Dict[str, object]:
    global recognizer, recognizer_ready

    with recognizer_lock:
        recognizer = None
        recognizer_ready = False

    try:
        gc.collect()
    except Exception:
        pass

    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass

    console.print("[yellow]Qwen3-ASR 模型已释放", end="\n\n")
    return {"released": True}


def touch_recognizer() -> None:
    return


def get_recognizer() -> Any:
    return recognizer


def get_recognizer_status() -> Dict[str, object]:
    current = recognizer
    return {
        "recognizer_ready": recognizer_ready,
        "asr_actual_device": getattr(current, "actual_device", None) if current is not None else None,
        "asr_using_cuda": bool(getattr(current, "using_cuda", False)) if current is not None else False,
        "asr_cuda_fallback": bool(getattr(current, "cuda_fallback", False)) if current is not None else False,
        "asr_gpu_name": getattr(current, "gpu_name", None) if current is not None else None,
        "asr_attn_impl": getattr(current, "attn_impl", None) if current is not None else None,
        "asr_load_dtype": getattr(current, "load_dtype", None) if current is not None else None,
        "model_loaded": current is not None,
    }
