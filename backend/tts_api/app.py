# coding: utf-8
"""
Standalone TTS HTTP service.
Run this with the TTS runtime selected by runtime.env (currently venv-tts311 on this machine)
to avoid qwen-asr / qwen-tts dependency conflicts.
"""

import os
import re
import threading
import time
import gc
from typing import Dict, List, Optional, Tuple

from flask import Flask, Response, jsonify, request
from flask_cors import CORS

from config import TTSConfig
from backend.tts.provider import create_tts_engine

TTS_API_PORT = int(os.getenv("TTS_API_PORT", "8002"))
tts_ready = False
tts_pool_lock = threading.Lock()
tts_lifecycle_lock = threading.Lock()
tts_attn_impl = "eager"
tts_dtype_resolved = "float32"
tts_quant_mode = "none"
tts_quant_backend = "none"
tts_quant_error: Optional[str] = None
tts_init_error: Optional[str] = None
tts_status = "idle"
tts_supported_speakers: List[str] = []
tts_model_load_ms: Optional[int] = None
tts_warmed = False
tts_warmup_ms: Optional[int] = None
tts_workers: List["TTSWorker"] = []
tts_parallel_workers_target = max(1, int(os.getenv("TTS_PARALLEL_WORKERS", "3")))
tts_parallel_min_workers = max(1, int(os.getenv("TTS_PARALLEL_MIN_WORKERS", "2")))
tts_parallel_workers_ready = 0
tts_parallel_mode = "single"
tts_parallel_degraded = False
tts_parallel_error: Optional[str] = None
tts_rr_counter = 0


def _reset_tts_runtime_state(status: str = "idle", init_error: Optional[str] = None):
    global tts_ready, tts_attn_impl, tts_dtype_resolved, tts_quant_mode, tts_quant_backend, tts_quant_error
    global tts_init_error, tts_status, tts_supported_speakers, tts_model_load_ms, tts_warmed, tts_warmup_ms
    global tts_workers, tts_parallel_workers_ready, tts_parallel_mode, tts_parallel_degraded, tts_parallel_error, tts_rr_counter
    tts_ready = False
    tts_attn_impl = "eager"
    tts_dtype_resolved = "float32"
    tts_quant_mode = "none"
    tts_quant_backend = "none"
    tts_quant_error = None
    tts_init_error = init_error
    tts_status = status
    tts_supported_speakers = []
    tts_model_load_ms = None
    tts_warmed = False
    tts_warmup_ms = None
    tts_workers = []
    tts_parallel_workers_ready = 0
    tts_parallel_mode = "single"
    tts_parallel_degraded = False
    tts_parallel_error = None
    tts_rr_counter = 0


class TTSWorker:
    def __init__(self, worker_id: int, engine):
        self.worker_id = worker_id
        self.engine = engine
        self.pending = 0
        self.lock = threading.Lock()
        self.ready = True
        self.error: Optional[str] = None

    def to_status(self) -> Dict[str, object]:
        return {
            "worker_id": self.worker_id,
            "ready": self.ready,
            "pending": self.pending,
            "error": self.error,
            "provider": getattr(self.engine, "provider", "unknown"),
            "attn_impl": getattr(self.engine, "attn_impl", "unknown"),
            "dtype_resolved": getattr(self.engine, "dtype_resolved", "unknown"),
            "quant_mode": getattr(self.engine, "quant_mode_resolved", "unknown"),
            "quant_backend": getattr(self.engine, "quant_backend", "unknown"),
        }


def split_tts_text_into_chunks(
    text: str,
    max_chars: int,
    min_chars: int,
    max_segments: int,
) -> Tuple[List[str], bool]:
    strong_delims = set("。！？!?；;…\n")
    weak_delims = set("，,、：:")
    normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    normalized = re.sub(r"[ \t]+", " ", normalized).strip()
    if not normalized:
        return [], False

    max_chars = max(10, int(max_chars))
    min_chars = max(1, min(int(min_chars), max_chars))
    max_segments = max(1, int(max_segments))

    def _split_by_delims(value: str, delims: set) -> List[str]:
        segments: List[str] = []
        buf: List[str] = []
        for ch in value:
            buf.append(ch)
            if ch in delims:
                segment = "".join(buf).strip()
                if segment:
                    segments.append(segment)
                buf = []
        if buf:
            segment = "".join(buf).strip()
            if segment:
                segments.append(segment)
        return segments

    primary = _split_by_delims(normalized, strong_delims) or [normalized]
    second_pass: List[str] = []
    for segment in primary:
        if len(segment) <= max_chars:
            second_pass.append(segment)
            continue
        weak_split = _split_by_delims(segment, weak_delims) or [segment]
        for weak_seg in weak_split:
            if len(weak_seg) <= max_chars:
                second_pass.append(weak_seg)
            else:
                for i in range(0, len(weak_seg), max_chars):
                    hard_seg = weak_seg[i : i + max_chars].strip()
                    if hard_seg:
                        second_pass.append(hard_seg)

    merged: List[str] = []
    for segment in second_pass:
        piece = segment.strip()
        if not piece:
            continue
        if merged and len(piece) < min_chars and len(merged[-1]) + len(piece) <= max_chars:
            merged[-1] = merged[-1] + piece
            continue
        if merged and len(merged[-1]) < min_chars and len(merged[-1]) + len(piece) <= max_chars:
            merged[-1] = merged[-1] + piece
            continue
        merged.append(piece)

    truncated = False
    if len(merged) > max_segments:
        merged = merged[:max_segments]
        truncated = True
    return merged, truncated


def _build_worker_pool(count: int):
    attn_mode = os.getenv("TTS_ATTN_MODE", "auto")
    workers: List[TTSWorker] = []
    for idx in range(count):
        engine = create_tts_engine(
            model_path=TTSConfig.local_model_dir,
            device=TTSConfig.device,
            sample_rate=TTSConfig.sample_rate,
            attn_mode=attn_mode,
            load_in_4bit=getattr(TTSConfig, "load_in_4bit", False),
            quant_backend=getattr(TTSConfig, "quant_backend", "bitsandbytes"),
            gen_do_sample=getattr(TTSConfig, "gen_do_sample", False),
            gen_max_new_tokens=getattr(TTSConfig, "gen_max_new_tokens", 768),
            gen_temperature=getattr(TTSConfig, "gen_temperature", 0.8),
            gen_top_p=getattr(TTSConfig, "gen_top_p", 1.0),
        )
        workers.append(TTSWorker(worker_id=idx, engine=engine))
    return workers


def init_tts_engine_sync():
    global tts_ready, tts_attn_impl, tts_dtype_resolved, tts_quant_mode, tts_quant_backend, tts_quant_error, tts_init_error, tts_status, tts_supported_speakers, tts_model_load_ms, tts_warmed, tts_warmup_ms
    global tts_workers, tts_parallel_workers_ready, tts_parallel_mode, tts_parallel_degraded, tts_parallel_error, tts_rr_counter
    with tts_lifecycle_lock:
        if tts_ready and tts_workers:
            tts_status = "healthy"
            return
        tts_status = "loading"
    load_t0 = time.perf_counter()
    tts_rr_counter = 0
    print(
        f"[TTS] model loading start device={TTSConfig.device} "
        f"dtype_mode={getattr(TTSConfig, 'cuda_dtype', 'auto')} "
        f"load_in_4bit={getattr(TTSConfig, 'load_in_4bit', False)} "
        f"quant_backend={getattr(TTSConfig, 'quant_backend', 'bitsandbytes')} "
        f"parallel_target={tts_parallel_workers_target} parallel_min={tts_parallel_min_workers}",
        flush=True,
    )
    if not getattr(TTSConfig, "enabled", True):
        tts_ready = False
        tts_init_error = "TTS disabled by config"
        tts_status = "degraded"
        tts_dtype_resolved = "float32"
        tts_quant_mode = "none"
        tts_quant_backend = "none"
        tts_quant_error = None
        tts_supported_speakers = []
        tts_model_load_ms = None
        tts_warmed = False
        tts_warmup_ms = None
        tts_workers = []
        tts_parallel_workers_ready = 0
        tts_parallel_mode = "single"
        tts_parallel_degraded = False
        tts_parallel_error = tts_init_error
        return

    try:
        candidates: List[int] = []
        for item in (tts_parallel_workers_target, tts_parallel_min_workers, 1):
            if item >= 1 and item not in candidates:
                candidates.append(item)

        selected_workers: List[TTSWorker] = []
        selected_error: Optional[str] = None
        for worker_count in candidates:
            try:
                print(f"[TTS] trying worker_count={worker_count}", flush=True)
                selected_workers = _build_worker_pool(worker_count)
                selected_error = None
                break
            except Exception as worker_exc:
                selected_error = str(worker_exc)
                print(f"[TTS] worker_count={worker_count} init failed error={selected_error}", flush=True)

        if not selected_workers:
            raise RuntimeError(selected_error or "Failed to initialize any TTS worker")

        tts_workers = selected_workers
        primary = tts_workers[0].engine
        tts_attn_impl = getattr(primary, "attn_impl", "eager")
        tts_dtype_resolved = getattr(primary, "dtype_resolved", "float32")
        tts_quant_mode = getattr(primary, "quant_mode_resolved", "none")
        tts_quant_backend = getattr(primary, "quant_backend", "none")
        tts_quant_error = getattr(primary, "quant_error", "") or None
        tts_init_error = getattr(primary, "init_error", "") or None
        tts_supported_speakers = list(getattr(primary, "supported_speakers", []) or [])
        tts_parallel_workers_ready = len(tts_workers)
        tts_parallel_mode = "multi" if tts_parallel_workers_ready > 1 else "single"
        tts_parallel_degraded = tts_parallel_workers_ready < tts_parallel_workers_target
        tts_parallel_error = None
        if tts_parallel_degraded:
            tts_parallel_error = (
                f"Requested {tts_parallel_workers_target} workers, "
                f"running with {tts_parallel_workers_ready}"
            )

        warmup_t0 = time.perf_counter()
        warmup_text = (getattr(TTSConfig, "warmup_text", "") or "").strip()
        if warmup_text:
            for worker in tts_workers:
                speaker = (TTSConfig.default_speaker or "").strip() or None
                instruction = (getattr(TTSConfig, "default_instruction", "") or "").strip() or None
                with worker.lock:
                    worker.engine.synthesize_wav_bytes(
                        text=warmup_text,
                        speaker=speaker,
                        speed=1.0,
                        instruction=instruction,
                    )
            tts_warmed = True
            tts_warmup_ms = int((time.perf_counter() - warmup_t0) * 1000)
        else:
            tts_warmed = True
            tts_warmup_ms = 0

        tts_model_load_ms = int((time.perf_counter() - load_t0) * 1000)
        tts_ready = True
        tts_status = "healthy"
        print(
            f"[TTS] model ready load_ms={tts_model_load_ms} device={TTSConfig.device} "
            f"dtype={tts_dtype_resolved} attn={tts_attn_impl} quant={tts_quant_mode}:{tts_quant_backend} "
            f"speakers={len(tts_supported_speakers)} workers={tts_parallel_workers_ready}/{tts_parallel_workers_target} "
            f"warmed={tts_warmed} warmup_ms={tts_warmup_ms} "
            f"gen(do_sample={getattr(TTSConfig, 'gen_do_sample', False)},"
            f"max_new_tokens={getattr(TTSConfig, 'gen_max_new_tokens', 768)},"
            f"temperature={getattr(TTSConfig, 'gen_temperature', 0.8)},"
            f"top_p={getattr(TTSConfig, 'gen_top_p', 1.0)})",
            flush=True,
        )
    except Exception as exc:
        tts_ready = False
        tts_workers = []
        tts_dtype_resolved = "float32"
        tts_quant_mode = "none"
        tts_quant_backend = "none"
        tts_quant_error = str(exc) if getattr(TTSConfig, "load_in_4bit", False) else None
        tts_init_error = str(exc)
        tts_status = "degraded"
        tts_supported_speakers = []
        tts_model_load_ms = int((time.perf_counter() - load_t0) * 1000)
        tts_warmed = False
        tts_warmup_ms = None
        tts_parallel_workers_ready = 0
        tts_parallel_mode = "single"
        tts_parallel_degraded = True
        tts_parallel_error = tts_init_error
        print(f"[TTS] model loading failed load_ms={tts_model_load_ms} error={tts_init_error}", flush=True)


def wait_for_tts_ready(timeout_sec: float, require_warmed: bool = True) -> Dict[str, object]:
    deadline = time.monotonic() + max(1.0, float(timeout_sec))
    while time.monotonic() < deadline:
        if tts_status == "healthy" and tts_ready and bool(tts_workers):
            if not require_warmed or tts_warmed:
                return {
                    "success": True,
                    "status": tts_status,
                    "tts_model_loaded": True,
                    "tts_warmed": bool(tts_warmed),
                    "tts_warmup_ms": tts_warmup_ms,
                    "tts_model_load_ms": tts_model_load_ms,
                }
        if tts_status == "degraded":
            return {
                "success": False,
                "status": tts_status,
                "error": tts_init_error or "TTS model loading failed",
                "tts_model_loaded": False,
                "tts_warmed": bool(tts_warmed),
                "tts_warmup_ms": tts_warmup_ms,
                "tts_model_load_ms": tts_model_load_ms,
            }
        time.sleep(0.1)
    return {
        "success": False,
        "status": tts_status,
        "error": f"TTS load timeout ({timeout_sec}s)",
        "tts_model_loaded": bool(tts_ready and tts_workers),
        "tts_warmed": bool(tts_warmed),
        "tts_warmup_ms": tts_warmup_ms,
        "tts_model_load_ms": tts_model_load_ms,
    }


def resolve_request_speaker(speaker: Optional[str]) -> Tuple[Optional[str], Optional[str], bool]:
    requested = (speaker or "").strip() or None
    fallback = (TTSConfig.default_speaker or "").strip() or None

    if not tts_workers:
        return fallback or requested, requested, False

    resolver = getattr(tts_workers[0].engine, "resolve_speaker", None)
    if callable(resolver):
        resolved, fallback_applied = resolver(requested, fallback)
        return resolved, requested, bool(fallback_applied)

    return requested or fallback, requested, False


def _pick_worker() -> TTSWorker:
    global tts_rr_counter
    ready_workers = [worker for worker in tts_workers if worker.ready]
    if not ready_workers:
        raise RuntimeError("No ready TTS workers")
    min_pending = min(worker.pending for worker in ready_workers)
    candidates = [worker for worker in ready_workers if worker.pending == min_pending]
    if len(candidates) == 1:
        worker = candidates[0]
    else:
        worker = candidates[tts_rr_counter % len(candidates)]
        tts_rr_counter = (tts_rr_counter + 1) % 1000000
    worker.pending += 1
    return worker


def synthesize_text_with_tts(
    text: str,
    speaker: Optional[str],
    speed: float,
    instruction: Optional[str] = None,
) -> Tuple[bytes, int]:
    if not tts_workers or not tts_ready:
        raise RuntimeError("TTS engine not initialized")

    content = (text or "").strip()
    if not content:
        raise ValueError("No text provided")
    if len(content) > getattr(TTSConfig, "max_text_len", 300):
        content = content[: getattr(TTSConfig, "max_text_len", 300)]

    normalized_speed = max(0.5, min(2.0, float(speed if isinstance(speed, (int, float)) else 1.0)))
    normalized_speaker = (speaker or TTSConfig.default_speaker or "").strip() or None
    normalized_instruction = (instruction or getattr(TTSConfig, "default_instruction", "") or "").strip() or None
    with tts_pool_lock:
        worker = _pick_worker()
    try:
        with worker.lock:
            wav_bytes = worker.engine.synthesize_wav_bytes(
                text=content,
                speaker=normalized_speaker,
                speed=normalized_speed,
                instruction=normalized_instruction,
            )
        return wav_bytes, worker.worker_id
    finally:
        with tts_pool_lock:
            worker.pending = max(0, worker.pending - 1)


def start_tts_load_async() -> Dict[str, object]:
    global tts_status
    with tts_lifecycle_lock:
        if not getattr(TTSConfig, "enabled", True):
            tts_status_payload = tts_status
            return {"success": False, "status": tts_status_payload, "error": "TTS is disabled in config"}
        if tts_status == "loading":
            return {"success": True, "status": "loading", "already_loading": True}
        if tts_ready and tts_workers:
            return {"success": True, "status": "healthy", "already_loaded": True}
        tts_status = "loading"
        thread = threading.Thread(target=init_tts_engine_sync, daemon=True)
        thread.start()
        return {"success": True, "status": "loading", "started": True}


def unload_tts_engine_sync() -> Dict[str, object]:
    with tts_lifecycle_lock:
        if tts_status == "loading":
            return {
                "success": False,
                "status": "loading",
                "error": "TTS model is loading and cannot be unloaded yet",
            }
        with tts_pool_lock:
            had_loaded = bool(tts_workers) or bool(tts_ready)
            _reset_tts_runtime_state(status="idle", init_error=None)
    try:
        gc.collect()
    except Exception:
        pass
    try:
        import torch  # type: ignore
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass
    return {
        "success": True,
        "status": "idle",
        "unloaded": bool(had_loaded),
        "already_unloaded": not bool(had_loaded),
    }


def create_app() -> Flask:
    app = Flask(__name__)
    CORS(app)
    app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024

    @app.route("/api/health", methods=["GET"])
    def health():
        return jsonify(
            {
                "status": tts_status,
                "service": "CapsWriter TTS API",
                "tts_model_loaded": tts_ready and bool(tts_workers),
                "tts_attn_impl": tts_attn_impl,
                "tts_dtype_resolved": tts_dtype_resolved,
                "tts_quant_mode": tts_quant_mode,
                "tts_quant_backend": tts_quant_backend,
                "tts_quant_error": tts_quant_error,
                "tts_device": TTSConfig.device,
                "tts_cuda_dtype_mode": getattr(TTSConfig, "cuda_dtype", "auto"),
                "tts_load_in_4bit": getattr(TTSConfig, "load_in_4bit", False),
                "tts_init_error": tts_init_error,
                "tts_model_load_ms": tts_model_load_ms,
                "tts_warmed": tts_warmed,
                "tts_warmup_ms": tts_warmup_ms,
                "tts_default_speaker": TTSConfig.default_speaker,
                "tts_default_instruction": getattr(TTSConfig, "default_instruction", ""),
                "tts_provider": getattr(tts_workers[0].engine, "provider", getattr(TTSConfig, "provider", "qwen_tts")) if tts_workers else getattr(TTSConfig, "provider", "qwen_tts"),
                "tts_supported_speakers": tts_supported_speakers,
                "tts_supports_instruction": bool(
                    getattr(tts_workers[0].engine, "supports_instruction", False)
                ) if tts_workers else False,
                "tts_model_type": getattr(tts_workers[0].engine, "model_type", "unknown") if tts_workers else "unknown",
                "tts_model_size": getattr(tts_workers[0].engine, "model_size", "unknown") if tts_workers else "unknown",
                "tts_parallel_workers_target": tts_parallel_workers_target,
                "tts_parallel_workers_ready": tts_parallel_workers_ready,
                "tts_parallel_mode": tts_parallel_mode,
                "tts_parallel_degraded": tts_parallel_degraded,
                "tts_parallel_error": tts_parallel_error,
                "tts_worker_statuses": [worker.to_status() for worker in tts_workers],
            }
        )

    @app.route("/api/tts/load", methods=["POST"])
    def load():
        if not getattr(TTSConfig, "enabled", True):
            return jsonify({"success": False, "error": "TTS is disabled in config"}), 503
        data = request.get_json(silent=True) or {}
        wait = bool(data.get("wait", False))
        require_warmed = bool(data.get("require_warmed", True))
        timeout_sec = float(data.get("timeout_sec", 45) or 45)
        payload = start_tts_load_async()
        if wait and payload.get("success"):
            ready_payload = wait_for_tts_ready(timeout_sec, require_warmed=require_warmed)
            payload = {**payload, **ready_payload}
        elif payload.get("already_loaded"):
            payload["tts_model_loaded"] = True
            payload["tts_warmed"] = bool(tts_warmed)
            payload["tts_warmup_ms"] = tts_warmup_ms
            payload["tts_model_load_ms"] = tts_model_load_ms
        status_code = 200 if payload.get("success") else 503
        return jsonify(payload), status_code

    @app.route("/api/tts/unload", methods=["POST"])
    def unload():
        payload = unload_tts_engine_sync()
        status_code = 200 if payload.get("success") else 409
        return jsonify(payload), status_code

    @app.route("/api/tts/speak", methods=["POST"])
    def speak():
        req_t0 = time.perf_counter()
        trace_id = "-"
        try:
            if not getattr(TTSConfig, "enabled", True):
                return jsonify({"success": False, "error": "TTS is disabled in config"}), 503
            if tts_status == "loading":
                return jsonify({"success": False, "error": "TTS model is loading"}), 503
            if not tts_workers or not tts_ready:
                return jsonify({"success": False, "error": tts_init_error or "TTS model is not loaded"}), 503

            data = request.get_json(silent=True) or {}
            if isinstance(data.get("trace_id"), str):
                trace_id = data.get("trace_id").strip() or "-"
            text = (data.get("text") or "").strip()
            if not text:
                return jsonify({"success": False, "error": "No text provided"}), 400

            speed_raw = data.get("speed", 1.0)
            try:
                speed = float(speed_raw)
            except (TypeError, ValueError):
                speed = 1.0
            instruction = data.get("instruction") if isinstance(data.get("instruction"), str) else None
            if isinstance(instruction, str):
                instruction = instruction.strip() or None

            resolved_speaker, requested_speaker, fallback_applied = resolve_request_speaker(data.get("speaker"))
            if fallback_applied:
                print(
                    f"[TTS] trace_id={trace_id} speaker fallback requested={requested_speaker!r} "
                    f"resolved={resolved_speaker!r} available={tts_supported_speakers}",
                    flush=True,
                )
            print(
                f"[TTS] trace_id={trace_id} synth request text_len={len(text)} speaker={resolved_speaker!r} "
                f"instruction={'yes' if instruction else 'no'} "
                f"device={TTSConfig.device} dtype={tts_dtype_resolved} attn={tts_attn_impl} "
                f"quant={tts_quant_mode}:{tts_quant_backend}",
                flush=True,
            )

            synth_t0 = time.perf_counter()
            wav_bytes, worker_id = synthesize_text_with_tts(
                text=text,
                speaker=resolved_speaker,
                speed=speed,
                instruction=instruction,
            )
            synth_ms = int((time.perf_counter() - synth_t0) * 1000)
            total_ms = int((time.perf_counter() - req_t0) * 1000)
            print(
                f"[TTS] trace_id={trace_id} synth success worker={worker_id} text_len={len(text)} audio_bytes={len(wav_bytes)} "
                f"synth_ms={synth_ms} total_ms={total_ms}",
                flush=True,
            )
            return Response(
                wav_bytes,
                mimetype="audio/wav",
                headers={
                    "Content-Type": "audio/wav",
                    "Cache-Control": "no-store",
                    "X-TTS-Trace-Id": trace_id,
                    "X-TTS-Worker-Id": str(worker_id),
                },
            )
        except Exception as exc:
            error_text = str(exc)
            total_ms = int((time.perf_counter() - req_t0) * 1000)
            print(f"[TTS] trace_id={trace_id} synth failed total_ms={total_ms} error={error_text}", flush=True)
            payload = {"success": False, "error": error_text}
            if "device-side assert" in error_text.lower() or "cuda error" in error_text.lower():
                payload["hint"] = "CUDA runtime failed; try TTS_CUDA_DTYPE=bfloat16 or switch TTS_DEVICE"
            return jsonify(payload), 500

    @app.route("/api/tts/plan", methods=["POST"])
    def plan():
        req_t0 = time.perf_counter()
        trace_id = "-"
        try:
            data = request.get_json(silent=True) or {}
            if isinstance(data.get("trace_id"), str):
                trace_id = data.get("trace_id").strip() or "-"
            text = (data.get("text") or "").strip()
            if not text:
                return jsonify({"success": False, "error": "No text provided"}), 400

            truncated = False
            max_input_len = max(getattr(TTSConfig, "plan_max_text_len", 4000), getattr(TTSConfig, "max_text_len", 300))
            if len(text) > max_input_len:
                text = text[:max_input_len]
                truncated = True

            max_chars_default = min(getattr(TTSConfig, "chunk_max_chars", 60), getattr(TTSConfig, "max_text_len", 300))
            max_chars_raw = data.get("max_chars_per_chunk", max_chars_default)
            try:
                max_chars = int(max_chars_raw)
            except (TypeError, ValueError):
                max_chars = max_chars_default
            max_chars = max(20, min(max_chars, getattr(TTSConfig, "max_text_len", 300)))
            min_chars = max(1, min(getattr(TTSConfig, "chunk_min_chars", 12), max_chars))
            max_segments = max(1, getattr(TTSConfig, "plan_max_segments", 120))

            chunks, segment_truncated = split_tts_text_into_chunks(
                text=text,
                max_chars=max_chars,
                min_chars=min_chars,
                max_segments=max_segments,
            )
            truncated = truncated or segment_truncated
            payload_chunks = [
                {
                    "index": idx,
                    "text": chunk,
                    "est_chars": len(chunk),
                }
                for idx, chunk in enumerate(chunks)
            ]
            elapsed_ms = int((time.perf_counter() - req_t0) * 1000)
            longest = max((len(chunk) for chunk in chunks), default=0)
            print(
                f"[TTS] trace_id={trace_id} plan success in_len={len(text)} chunks={len(chunks)} "
                f"max_chars={max_chars} longest={longest} truncated={truncated} ms={elapsed_ms}",
                flush=True,
            )
            return jsonify(
                {
                    "success": True,
                    "trace_id": trace_id,
                    "chunks": payload_chunks,
                    "total_chunks": len(payload_chunks),
                    "truncated": truncated,
                }
            )
        except Exception as exc:
            elapsed_ms = int((time.perf_counter() - req_t0) * 1000)
            print(f"[TTS] trace_id={trace_id} plan failed ms={elapsed_ms} error={exc}", flush=True)
            return jsonify({"success": False, "error": str(exc)}), 500

    return app


def main():
    app = create_app()
    listen_host = getattr(TTSConfig, "api_host", "127.0.0.1")
    print(f"[TTS] api listening on http://{listen_host}:{TTS_API_PORT}", flush=True)
    app.run(host=listen_host, port=TTS_API_PORT, threaded=True, debug=False)


if __name__ == "__main__":
    main()
