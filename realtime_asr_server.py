# coding: utf-8
"""Independent realtime Qwen3-ASR WebSocket service for CapsWriter."""

import asyncio
import gc
import json
import os
import signal
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import numpy as np
import torch
import websockets

BASE_DIR = Path(__file__).resolve().parent
os.environ.setdefault("OLLAMA_MODELS", str(BASE_DIR / "models" / "ollama"))
os.environ.setdefault("FLASH_ATTENTION_FORCE_BUILD", "FALSE")
os.environ.setdefault("TRANSFORMERS_NO_ADVISORY_WARNINGS", "1")
os.chdir(str(BASE_DIR))

from config import ASRConfig  # noqa: E402
from backend.asr.hotword_manager import HotwordManager  # noqa: E402
from util.server_cosmic import console  # noqa: E402
from util.text_normalizer import normalize_asr_text  # noqa: E402

try:
    from http_api_server import normalize_translate_target, translate_text_with_ollama
except Exception:
    normalize_translate_target = None
    translate_text_with_ollama = None


REALTIME_HOST = os.getenv("ASR_REALTIME_HOST", "0.0.0.0")
REALTIME_PORT = int(os.getenv("ASR_REALTIME_PORT", "8003"))
REALTIME_IDLE_TIMEOUT_SEC = int(os.getenv("ASR_REALTIME_IDLE_TIMEOUT_SEC", "900"))
DEFAULT_SAMPLE_RATE = 16000
PARTIAL_INTERVAL_SEC = float(os.getenv("ASR_REALTIME_PARTIAL_INTERVAL_SEC", "1.5"))
MIN_PARTIAL_AUDIO_SEC = float(os.getenv("ASR_REALTIME_MIN_PARTIAL_AUDIO_SEC", "3.0"))
ROLLING_WINDOW_SEC = float(os.getenv("ASR_REALTIME_ROLLING_WINDOW_SEC", "18"))
MAX_SEGMENT_SEC = float(os.getenv("ASR_REALTIME_MAX_SEGMENT_SEC", "20"))
FINAL_FULL_TRANSCRIBE_MAX_SEC = float(os.getenv("ASR_REALTIME_FINAL_FULL_TRANSCRIBE_MAX_SEC", "25"))
FINISH_PARTIAL_WAIT_SEC = float(os.getenv("ASR_REALTIME_FINISH_PARTIAL_WAIT_SEC", "1.0"))
STABLE_CONFIRMATIONS = int(os.getenv("ASR_REALTIME_STABLE_CONFIRMATIONS", "2"))
SEND_LOADING_EVENT = os.getenv("ASR_REALTIME_SEND_LOADING", "0") == "1"
AUTO_FINAL_ON_SILENCE = os.getenv("ASR_REALTIME_AUTO_FINAL_ON_SILENCE", "0") == "1"


def common_prefix(left: str, right: str) -> str:
    index = 0
    limit = min(len(left), len(right))
    while index < limit and left[index] == right[index]:
        index += 1
    return left[:index].rstrip()


def merge_by_overlap(prefix_text: str, suffix_text: str) -> str:
    prefix_text = normalize_asr_text(prefix_text or "")
    suffix_text = normalize_asr_text(suffix_text or "")
    if not prefix_text:
        return suffix_text
    if not suffix_text:
        return prefix_text
    if suffix_text in prefix_text:
        return prefix_text
    if prefix_text in suffix_text:
        return suffix_text

    limit = min(len(prefix_text), len(suffix_text))
    for size in range(limit, 0, -1):
        if prefix_text[-size:] == suffix_text[:size]:
            return prefix_text + suffix_text[size:]
    return prefix_text + suffix_text


class RealtimeVAD:
    def __init__(self, sample_rate: int) -> None:
        self.sample_rate = sample_rate
        self.frame_samples = int(sample_rate * 0.03)
        self.rms_threshold = float(os.getenv("ASR_REALTIME_RMS_VAD_THRESHOLD", "0.006"))
        self.webrtc = None
        try:
            import webrtcvad  # type: ignore

            aggressiveness = int(os.getenv("ASR_REALTIME_WEBRTC_VAD_AGGRESSIVENESS", "2"))
            self.webrtc = webrtcvad.Vad(max(0, min(3, aggressiveness)))
        except Exception as exc:
            console.print(f"[yellow]webrtcvad 不可用，使用 RMS VAD fallback: {exc}")

    def rms_has_speech(self, samples: np.ndarray) -> bool:
        squared = np.multiply(samples, samples, dtype=np.float32)
        return float(np.sqrt(np.mean(squared))) >= self.rms_threshold

    def has_speech(self, samples: np.ndarray) -> bool:
        if samples.size == 0:
            return False

        if self.webrtc is None or self.frame_samples <= 0:
            return self.rms_has_speech(samples)

        pcm = np.clip(samples, -1.0, 1.0)
        pcm16 = (pcm * 32767.0).astype("<i2", copy=False)
        speech_frames = 0
        total_frames = 0
        for start in range(0, len(pcm16) - self.frame_samples + 1, self.frame_samples):
            frame = pcm16[start : start + self.frame_samples].tobytes()
            total_frames += 1
            try:
                if self.webrtc.is_speech(frame, self.sample_rate):
                    speech_frames += 1
            except Exception:
                return self.rms_has_speech(samples)
        return speech_frames > 0 or (total_frames == 0 and self.rms_has_speech(samples))


@dataclass
class RealtimeConfig:
    sample_rate: int = DEFAULT_SAMPLE_RATE
    language: Optional[str] = None
    hotword: str = ""
    optimize_mode: str = "none"
    translate_target: str = "zh"
    context: str = ""
    context_terms: list[str] | None = None


class QwenRealtimeASR:
    def __init__(self) -> None:
        if not torch.cuda.is_available():
            raise RuntimeError("Realtime ASR requires CUDA, but torch.cuda.is_available() is false")

        from qwen_asr import Qwen3ASRModel

        self.runtime = os.getenv("QWEN_ASR_RUNTIME", "transformers").strip().lower()
        model_path = os.getenv("QWEN_ASR_MODEL", ASRConfig.qwen_model)
        max_new_tokens = int(os.getenv("QWEN_ASR_VLLM_MAX_NEW_TOKENS", "256"))
        max_inference_batch_size = int(os.getenv("QWEN_ASR_MAX_INFERENCE_BATCH_SIZE", "1"))

        if self.runtime == "transformers":
            console.print(f"[cyan]载入 Qwen3-ASR transformers 模型：{model_path}")
            self.model = Qwen3ASRModel.from_pretrained(
                model_path,
                device_map=os.getenv("QWEN_ASR_TRANSFORMERS_DEVICE_MAP", "cuda:0"),
                dtype=torch.float16,
                max_inference_batch_size=max_inference_batch_size,
                max_new_tokens=max_new_tokens,
            )
            self.lock = asyncio.Lock()
            console.print("[green4]Qwen3-ASR transformers 模型载入完成")
            return

        from qwen_asr.core.vllm_backend import Qwen3ASRForConditionalGeneration
        from vllm import ModelRegistry

        gpu_memory_utilization = float(os.getenv("QWEN_ASR_VLLM_GPU_MEMORY_UTILIZATION", "0.45"))
        max_model_len = int(os.getenv("QWEN_ASR_VLLM_MAX_MODEL_LEN", "4096"))
        max_num_seqs = int(os.getenv("QWEN_ASR_VLLM_MAX_NUM_SEQS", "1"))
        enforce_eager = os.getenv("QWEN_ASR_VLLM_ENFORCE_EAGER", "1") != "0"
        architecture = os.getenv("QWEN_ASR_VLLM_ARCHITECTURE", "Qwen3ASRForConditionalGeneration")

        ModelRegistry.register_model("Qwen3ASRForConditionalGeneration", Qwen3ASRForConditionalGeneration)

        console.print(f"[cyan]载入 Qwen3-ASR vLLM streaming 模型：{model_path}")
        self.model = Qwen3ASRModel.LLM(
            model=model_path,
            hf_overrides={"architectures": [architecture]},
            gpu_memory_utilization=gpu_memory_utilization,
            max_model_len=max_model_len,
            max_new_tokens=max_new_tokens,
            max_num_seqs=max_num_seqs,
            max_inference_batch_size=max_inference_batch_size,
            enforce_eager=enforce_eager,
            disable_log_stats=True,
            enable_prefix_caching=False,
            enable_chunked_prefill=False,
        )
        self.lock = asyncio.Lock()
        console.print("[green4]Qwen3-ASR vLLM streaming 模型载入完成")

    def init_state(self, config: RealtimeConfig) -> Any:
        if self.runtime == "transformers":
            return {
                "audio": [],
                "language": config.language,
                "context": config.context,
                "vad": RealtimeVAD(config.sample_rate),
                "total_samples": 0,
                "last_partial_samples": 0,
                "last_speech_samples": 0,
                "previous_text": "",
                "stable_prefix": "",
                "stable_hits": 0,
                "latest_text": "",
                "merged_text": "",
                "partial_task": None,
                "partial_task_started_samples": 0,
            }

        context = config.context if config.hotword.strip() else ""
        return self.model.init_streaming_state(
            context=context,
            language=config.language,
            unfixed_chunk_num=int(os.getenv("QWEN_ASR_STREAM_UNFIXED_CHUNK_NUM", "4")),
            unfixed_token_num=int(os.getenv("QWEN_ASR_STREAM_UNFIXED_TOKEN_NUM", "32")),
            chunk_size_sec=float(os.getenv("QWEN_ASR_STREAM_CHUNK_SIZE_SEC", "1.5")),
        )

    async def transcribe_audio(self, audio: np.ndarray, language: Optional[str], context: str) -> str:
        async with self.lock:
            result = await asyncio.to_thread(
                self.model.transcribe,
                audio=(audio, DEFAULT_SAMPLE_RATE),
                context=context,
                language=language,
            )
        text = str(getattr(result[0], "text", "") or "") if result else ""
        return normalize_asr_text(text)

    def consume_partial_task(self, state: Any) -> str:
        task = state.get("partial_task")
        if task is None or not task.done():
            return ""

        state["partial_task"] = None
        try:
            window_text = task.result()
        except Exception as exc:
            console.print(f"[yellow]Realtime ASR partial 识别失败，跳过本次 partial: {exc}")
            return ""

        if not window_text:
            return ""

        previous_text = state.get("previous_text") or ""
        prefix = common_prefix(previous_text, window_text) if previous_text else ""
        if prefix and prefix == state.get("stable_prefix", ""):
            state["stable_hits"] = int(state.get("stable_hits", 0)) + 1
        else:
            state["stable_prefix"] = prefix
            state["stable_hits"] = 1 if prefix else 0

        if (
            int(state.get("stable_hits", 0)) >= STABLE_CONFIRMATIONS
            and len(state.get("stable_prefix", "")) > len(previous_text) // 2
            and int(state.get("total_samples", 0)) > int(MAX_SEGMENT_SEC * DEFAULT_SAMPLE_RATE)
        ):
            segment_text = state.get("stable_prefix", "") or window_text
        else:
            segment_text = window_text

        state["previous_text"] = window_text
        state["merged_text"] = merge_by_overlap(state.get("merged_text", ""), segment_text)
        state["latest_text"] = state["merged_text"]
        return str(state.get("latest_text") or window_text)

    def maybe_start_partial_task(self, state: Any) -> None:
        if state.get("partial_task") is not None:
            return

        audio_parts = state.get("audio") or []
        if not audio_parts:
            return

        min_samples = int(MIN_PARTIAL_AUDIO_SEC * DEFAULT_SAMPLE_RATE)
        interval_samples = int(PARTIAL_INTERVAL_SEC * DEFAULT_SAMPLE_RATE)
        total_samples = int(state.get("total_samples", 0))
        last_partial_samples = int(state.get("last_partial_samples", 0))
        if total_samples < min_samples or total_samples - last_partial_samples < interval_samples:
            return

        state["last_partial_samples"] = total_samples
        window_samples = max(min_samples, int(ROLLING_WINDOW_SEC * DEFAULT_SAMPLE_RATE))
        audio = np.concatenate(audio_parts).astype(np.float32, copy=False)
        window_audio = audio[-window_samples:] if audio.size > window_samples else audio
        language = state.get("language")
        context = state.get("context") or ""
        state["partial_task_started_samples"] = total_samples
        state["partial_task"] = asyncio.create_task(self.transcribe_audio(window_audio, language, context))

    async def streaming_transcribe(self, samples: np.ndarray, state: Any) -> str:
        if self.runtime == "transformers":
            state["audio"].append(samples.copy())
            state["total_samples"] = int(state.get("total_samples", 0)) + int(samples.size)

            vad = state.get("vad")
            has_speech = True if vad is None else bool(vad.has_speech(samples))
            if has_speech:
                state["last_speech_samples"] = state["total_samples"]

            if not has_speech and not AUTO_FINAL_ON_SILENCE:
                return self.consume_partial_task(state)

            text = self.consume_partial_task(state)
            self.maybe_start_partial_task(state)
            return text

        async with self.lock:
            await asyncio.to_thread(self.model.streaming_transcribe, samples, state)
            return str(getattr(state, "text", "") or "")

    async def finish_streaming_transcribe(self, state: Any) -> str:
        if self.runtime == "transformers":
            audio_parts = state.get("audio") or []
            if not audio_parts:
                return ""
            audio = np.concatenate(audio_parts).astype(np.float32, copy=False)
            duration_sec = float(audio.size) / float(DEFAULT_SAMPLE_RATE)
            task = state.get("partial_task")
            if task is not None and not task.done() and FINISH_PARTIAL_WAIT_SEC > 0:
                try:
                    await asyncio.wait_for(asyncio.shield(task), timeout=FINISH_PARTIAL_WAIT_SEC)
                    self.consume_partial_task(state)
                except asyncio.TimeoutError:
                    pass
            latest_text = str(state.get("latest_text") or state.get("merged_text") or "").strip()
            if latest_text and duration_sec > FINAL_FULL_TRANSCRIBE_MAX_SEC:
                console.print(
                    f"[yellow]Realtime ASR final 使用滚动累计文本，避免 {duration_sec:.1f}s 长音频全量重识别超时"
                )
                return latest_text
            language = state.get("language")
            context = state.get("context") or ""
            async with self.lock:
                result = await asyncio.to_thread(
                    self.model.transcribe,
                    audio=(audio, DEFAULT_SAMPLE_RATE),
                    context=context,
                    language=language,
                )
            return str(getattr(result[0], "text", "") or "") if result else ""

        async with self.lock:
            await asyncio.to_thread(self.model.finish_streaming_transcribe, state)
            return str(getattr(state, "text", "") or "")


hotword_manager = HotwordManager()
asr_model: Optional[Any] = None
asr_model_lock = asyncio.Lock()
active_connections = 0
last_activity = time.monotonic()


def mark_activity() -> None:
    global last_activity
    last_activity = time.monotonic()


async def get_realtime_model() -> QwenRealtimeASR:
    global asr_model

    if asr_model is not None:
        mark_activity()
        return asr_model

    async with asr_model_lock:
        if asr_model is not None:
            mark_activity()
            return asr_model

        console.print("[yellow]Realtime ASR 模型未加载，收到 start 后开始加载...")
        asr_model = await asyncio.to_thread(QwenRealtimeASR)
        mark_activity()
        console.print("[green4]Realtime ASR 模型已准备就绪")
        return asr_model


def dumps_event(event_type: str, **payload: Any) -> str:
    return json.dumps({"type": event_type, **payload}, ensure_ascii=False)


async def send_event(websocket: Any, event_type: str, **payload: Any) -> None:
    await websocket.send(dumps_event(event_type, **payload))


def normalize_qwen_language(language: Any) -> Optional[str]:
    if not isinstance(language, str):
        return None

    raw = language.strip()
    if not raw:
        return None

    aliases = {
        "zh": "Chinese",
        "zh-cn": "Chinese",
        "zh_cn": "Chinese",
        "cn": "Chinese",
        "chinese": "Chinese",
        "中文": "Chinese",
        "普通话": "Chinese",
        "en": "English",
        "en-us": "English",
        "en_us": "English",
        "english": "English",
        "英文": "English",
        "yue": "Cantonese",
        "cantonese": "Cantonese",
        "粤语": "Cantonese",
        "ja": "Japanese",
        "jp": "Japanese",
        "japanese": "Japanese",
        "日语": "Japanese",
        "ko": "Korean",
        "kr": "Korean",
        "korean": "Korean",
        "韩语": "Korean",
    }
    return aliases.get(raw.lower(), raw[:1].upper() + raw[1:].lower())


def normalize_target(value: Any) -> str:
    if normalize_translate_target:
        return normalize_translate_target(value)
    raw = str(value or "zh").strip().lower()
    return "en" if raw in {"en", "english", "英文"} else "zh"


def parse_start_message(raw_message: Any) -> RealtimeConfig:
    if not isinstance(raw_message, str):
        raise ValueError("First websocket frame must be JSON start message")
    try:
        payload = json.loads(raw_message)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON start message: {exc}") from exc
    if payload.get("type") != "start":
        raise ValueError("First websocket message type must be start")

    sample_rate = int(payload.get("sample_rate") or DEFAULT_SAMPLE_RATE)
    if sample_rate != DEFAULT_SAMPLE_RATE:
        raise ValueError("Realtime ASR requires 16000 Hz mono PCM")

    language = normalize_qwen_language(payload.get("language"))
    optimize_mode = str(payload.get("optimize_mode") or "none").strip().lower()
    if optimize_mode not in {"none", "transcribe", "translate"}:
        optimize_mode = "none"

    hotword = str(payload.get("hotword") or "")
    hotword_payload = hotword_manager.build_model_context(hotword) if hotword.strip() else ("", [])
    return RealtimeConfig(
        sample_rate=sample_rate,
        language=language,
        hotword=hotword,
        optimize_mode=optimize_mode,
        translate_target=normalize_target(payload.get("translate_target")),
        context=hotword_payload[0],
        context_terms=hotword_payload[1],
    )


def int16le_to_float32(frame: bytes) -> np.ndarray:
    if len(frame) < 2:
        return np.zeros((0,), dtype=np.float32)
    if len(frame) % 2:
        frame = frame[:-1]
    pcm = np.frombuffer(frame, dtype="<i2")
    return (pcm.astype(np.float32) / 32768.0).astype(np.float32, copy=False)


def final_payload(raw_text: str, config: RealtimeConfig) -> dict[str, Any]:
    raw_asr_text = normalize_asr_text(raw_text or "")
    final_text, hotword_applied = hotword_manager.apply_postprocess(raw_asr_text)
    payload = {
        "text": final_text,
        "asr_text": final_text,
        "raw_asr_text": raw_asr_text,
        "hotword_applied": hotword_applied,
        "hotword_context_terms": config.context_terms or [],
        "translated_text": "",
        "postprocess_mode": "none",
        "translation_success": None,
        "translation_error": None,
    }
    if config.optimize_mode == "translate" and translate_text_with_ollama:
        try:
            translated = translate_text_with_ollama(final_text, config.translate_target)
            payload.update(
                {
                    "text": translated,
                    "translated_text": translated,
                    "postprocess_mode": "translate",
                    "translation_success": True,
                    "translation_error": None,
                }
            )
        except Exception as exc:
            payload.update(
                {
                    "postprocess_mode": "translate",
                    "translation_success": False,
                    "translation_error": str(exc),
                }
            )
    return payload


def request_path(websocket: Any) -> str:
    request = getattr(websocket, "request", None)
    path = getattr(request, "path", None)
    if path:
        return str(path)
    return str(getattr(websocket, "path", "") or "")


async def handle_connection(websocket: Any) -> None:
    global active_connections
    request_id = uuid.uuid4().hex
    path = request_path(websocket).split("?", 1)[0]

    if path and path != "/api/asr/realtime":
        await send_event(websocket, "error", success=False, request_id=request_id, error="Unknown websocket path")
        await websocket.close(code=1008, reason="Unknown path")
        return

    sample_count = 0
    last_partial = ""
    config = RealtimeConfig()
    started_at = time.time()
    state = None
    model: Optional[QwenRealtimeASR] = None

    active_connections += 1
    mark_activity()
    try:
        raw_start = await asyncio.wait_for(websocket.recv(), timeout=float(os.getenv("ASR_REALTIME_START_TIMEOUT_SEC", "10")))
        mark_activity()
        config = parse_start_message(raw_start)
        try:
            cold_start = asr_model is None
            if SEND_LOADING_EVENT:
                await send_event(
                    websocket,
                    "loading",
                    success=True,
                    request_id=request_id,
                    cold_start=cold_start,
                    message="Realtime ASR 模型准备中" if cold_start else "Realtime ASR 模型已加载",
                )
            model = await get_realtime_model()
            state = model.init_state(config)
        except Exception as exc:
            console.print(f"[red]Realtime ASR model load failed: {exc}")
            await send_event(websocket, "error", success=False, request_id=request_id, error=str(exc))
            await send_event(websocket, "closed", success=False, request_id=request_id, reason="model load failed")
            await websocket.close(code=1011, reason="model load failed")
            return

        await send_event(websocket, "ready", success=True, request_id=request_id, sample_rate=config.sample_rate)

        async for message in websocket:
            mark_activity()
            if isinstance(message, bytes):
                if len(message) < 2:
                    continue
                if len(message) % 2:
                    message = message[:-1]
                sample_count += len(message) // 2
                samples = int16le_to_float32(message)
                if samples.size == 0:
                    continue
                partial = await model.streaming_transcribe(samples, state)
                text = normalize_asr_text(partial)
                if text and text != last_partial:
                    last_partial = text
                    await send_event(
                        websocket,
                        "partial",
                        success=True,
                        request_id=request_id,
                        text=text,
                        asr_text=text,
                        duration=round(sample_count / config.sample_rate, 3),
                        language=str(config.language or ""),
                    )
                continue

            try:
                control = json.loads(message)
            except json.JSONDecodeError:
                await send_event(websocket, "error", success=False, request_id=request_id, error="Invalid control JSON")
                continue

            control_type = control.get("type")
            if control_type == "cancel":
                await send_event(websocket, "closed", success=True, request_id=request_id, reason="cancelled")
                await websocket.close(code=1000, reason="cancelled")
                return
            if control_type != "finish":
                await send_event(websocket, "error", success=False, request_id=request_id, error=f"Unknown control type: {control_type}")
                continue

            raw_final = await model.finish_streaming_transcribe(state)
            await send_event(
                websocket,
                "final",
                success=True,
                request_id=request_id,
                duration=round(sample_count / config.sample_rate, 3),
                language=str(config.language or ""),
                elapsed_ms=int((time.time() - started_at) * 1000),
                **final_payload(raw_final, config),
            )
            await send_event(websocket, "closed", success=True, request_id=request_id, reason="finished")
            await websocket.close(code=1000, reason="finished")
            return
    except Exception as exc:
        console.print(f"[red]Realtime ASR error: {exc}")
        try:
            await send_event(websocket, "error", success=False, request_id=request_id, error=str(exc))
            await send_event(websocket, "closed", success=False, request_id=request_id, reason="error")
        except Exception:
            pass
    finally:
        active_connections = max(0, active_connections - 1)
        mark_activity()


async def unload_reaper(stop_event: asyncio.Event) -> None:
    if REALTIME_IDLE_TIMEOUT_SEC <= 0:
        return
    while not stop_event.is_set():
        await asyncio.sleep(min(30, max(1, REALTIME_IDLE_TIMEOUT_SEC)))
        if active_connections:
            continue

        idle_for = time.monotonic() - last_activity
        if idle_for < REALTIME_IDLE_TIMEOUT_SEC:
            continue

        global asr_model
        if asr_model is None:
            continue

        console.print(
            f"[yellow]Realtime ASR 空闲 {idle_for:.0f}s，超过 ASR_REALTIME_IDLE_TIMEOUT_SEC={REALTIME_IDLE_TIMEOUT_SEC}s，开始卸载模型"
        )
        asr_model = None
        try:
            import torch  # type: ignore
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                try:
                    torch.cuda.ipc_collect()
                except Exception:
                    pass
        except Exception as exc:
            console.print(f"[yellow]Realtime ASR GPU cleanup exception: {exc}")
        gc.collect()
        mark_activity()


async def run_server() -> None:
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    console.rule("[green3]Realtime ASR WebSocket 服务已就绪")
    console.print(f"[green]Realtime ASR Server starting on ws://{REALTIME_HOST}:{REALTIME_PORT}/api/asr/realtime")
    console.print(f"[green]Realtime ASR idle timeout: {REALTIME_IDLE_TIMEOUT_SEC}s")
    reaper_task = asyncio.create_task(unload_reaper(stop_event))
    async with websockets.serve(
        handle_connection,
        REALTIME_HOST,
        REALTIME_PORT,
        max_size=int(os.getenv("ASR_REALTIME_MAX_FRAME_BYTES", "1048576")),
    ):
        await stop_event.wait()
    reaper_task.cancel()


def main() -> None:
    asyncio.run(run_server())


if __name__ == "__main__":
    main()
