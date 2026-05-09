import os
import struct
import subprocess
import tempfile
import time
from typing import Any, Dict, Optional, Tuple

import numpy as np

from backend.asr.runtime import get_recognizer, log_asr_timing, recognizer_lock
from backend.shared.console import console
from backend.shared.text_normalizer import merge_asr_tokens, normalize_asr_text
from config import ServerConfig


BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _looks_like_accelerator_error(error: Exception) -> bool:
    text = str(error).lower()
    markers = (
        "hip error",
        "invalid device function",
        "device-side assert",
        "cuda error",
        "rocblas",
        "miopen",
    )
    return any(marker in text for marker in markers)


def _wrap_accelerator_error(error: Exception) -> RuntimeError:
    return RuntimeError(
        "ASR GPU inference failed and CPU fallback is disabled. "
        f"Original error: {error}"
    )


def parse_wav_header(data: bytes) -> Tuple[Optional[Dict[str, Any]], Optional[int]]:
    if len(data) < 12:
        return None, None
    if data[0:4] != b"RIFF" or data[8:12] != b"WAVE":
        return None, None

    info: Dict[str, Any] = {
        "audio_format": None,
        "channels": None,
        "sample_rate": None,
        "bits_per_sample": None,
    }
    data_offset = None
    offset = 12
    while offset + 8 <= len(data):
        chunk_id = data[offset : offset + 4]
        chunk_size = struct.unpack("<I", data[offset + 4 : offset + 8])[0]
        chunk_data_start = offset + 8
        chunk_data_end = chunk_data_start + chunk_size
        if chunk_data_end > len(data):
            return None, None
        if chunk_id == b"fmt " and chunk_size >= 16:
            chunk = data[chunk_data_start:chunk_data_end]
            info["audio_format"] = struct.unpack("<H", chunk[0:2])[0]
            info["channels"] = struct.unpack("<H", chunk[2:4])[0]
            info["sample_rate"] = struct.unpack("<I", chunk[4:8])[0]
            info["bits_per_sample"] = struct.unpack("<H", chunk[14:16])[0]
        elif chunk_id == b"data":
            data_offset = chunk_data_start
            break
        offset = chunk_data_end + (chunk_size % 2)

    if data_offset is None or info["sample_rate"] is None:
        return None, None
    return info, data_offset


def compute_audio_stats(samples: np.ndarray, sample_rate: int) -> Dict[str, float]:
    sample_count = int(len(samples))
    if sample_count <= 0:
        return {
            "sample_count": 0,
            "duration_s": 0.0,
            "peak_abs": 0.0,
            "rms": 0.0,
            "active_ratio": 0.0,
        }

    peak_abs = float(np.max(np.abs(samples)))
    rms = float(np.sqrt(np.mean(np.square(samples))))
    active_ratio = float(np.mean(np.abs(samples) >= 0.0025))
    duration_s = sample_count / sample_rate
    return {
        "sample_count": sample_count,
        "duration_s": round(duration_s, 6),
        "peak_abs": round(peak_abs, 6),
        "rms": round(rms, 6),
        "active_ratio": round(active_ratio, 6),
    }


def transcribe_audio_data(audio_data: bytes, sample_rate: int = 16000, context: str = "") -> Dict[str, object]:
    recognizer = get_recognizer()
    if recognizer is None:
        raise RuntimeError("Recognizer not initialized")

    total_t0 = time.perf_counter()
    np_t0 = time.perf_counter()
    samples = np.frombuffer(audio_data, dtype=np.float32)
    np_frombuffer_ms = int((time.perf_counter() - np_t0) * 1000)
    duration = len(samples) / sample_rate
    audio_stats = compute_audio_stats(samples, sample_rate)

    stream_create_ms = 0
    accept_waveform_ms = 0
    lock_wait_ms = 0
    decode_ms = 0

    lock_t0 = time.perf_counter()
    with recognizer_lock:
        lock_wait_ms = int((time.perf_counter() - lock_t0) * 1000)
        t0 = time.perf_counter()
        stream = recognizer.create_stream()
        stream.context = context or ""
        stream_create_ms = int((time.perf_counter() - t0) * 1000)
        t0 = time.perf_counter()
        stream.accept_waveform(sample_rate, samples)
        accept_waveform_ms = int((time.perf_counter() - t0) * 1000)
        t0 = time.perf_counter()
        recognizer.decode_stream(stream, context=context)
        decode_ms = int((time.perf_counter() - t0) * 1000)

    post_t0 = time.perf_counter()
    tokens = list(getattr(stream.result, "tokens", []) or [])
    if tokens:
        text = normalize_asr_text(merge_asr_tokens(tokens))
    else:
        text = normalize_asr_text(getattr(stream.result, "text", "") or "")
    postprocess_ms = int((time.perf_counter() - post_t0) * 1000)
    total_ms = int((time.perf_counter() - total_t0) * 1000)

    console.print(
        f"[cyan]ASR decode[/cyan] duration={duration:.2f}s samples={audio_stats['sample_count']} "
        f"peak={audio_stats['peak_abs']:.6f} rms={audio_stats['rms']:.6f} "
        f"active_ratio={audio_stats['active_ratio']:.6f} text_len={len(text)}"
    )

    timing = {
        "audio_bytes": len(audio_data),
        "sample_rate": sample_rate,
        "samples": int(len(samples)),
        "audio_duration_s": round(duration, 3),
        "np_frombuffer_ms": np_frombuffer_ms,
        "lock_wait_ms": lock_wait_ms,
        "stream_create_ms": stream_create_ms,
        "accept_waveform_ms": accept_waveform_ms,
        "decode_ms": decode_ms,
        "postprocess_ms": postprocess_ms,
        "total_ms": total_ms,
    }
    if duration > 0:
        timing["total_rtf"] = round((total_ms / 1000.0) / duration, 3)
    stream_debug_timing = getattr(stream, "_debug_timing", None)
    if isinstance(stream_debug_timing, dict):
        timing.update(stream_debug_timing)

    return {
        "text": text,
        "duration": duration,
        "language": "zh-CN",
        "confidence": 0.95,
        "success": True,
        "timing": timing,
        "audio_stats": audio_stats,
        "context": context or "",
    }


def convert_to_wav_16k_mono(audio_path: str) -> bytes:
    ffmpeg_path = os.path.join(BASE_DIR, "ffmpeg.exe")
    if not os.path.exists(ffmpeg_path):
        ffmpeg_path = "ffmpeg"

    with tempfile.NamedTemporaryFile(suffix=".raw", delete=False) as tmp:
        tmp_path = tmp.name

    try:
        cmd = [
            ffmpeg_path,
            "-y",
            "-i",
            audio_path,
            "-ar",
            "16000",
            "-ac",
            "1",
            "-f",
            "f32le",
            "-acodec",
            "pcm_f32le",
            tmp_path,
        ]
        result = subprocess.run(cmd, capture_output=True, timeout=60)
        if result.returncode != 0:
            raise RuntimeError(f"FFmpeg conversion failed: {result.stderr.decode()}")
        with open(tmp_path, "rb") as file_obj:
            return file_obj.read()
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def convert_wav_bytes_to_f32_16k_mono(wav_data: bytes) -> bytes:
    ffmpeg_path = os.path.join(BASE_DIR, "ffmpeg.exe")
    if not os.path.exists(ffmpeg_path):
        ffmpeg_path = "ffmpeg"

    process = subprocess.Popen(
        [ffmpeg_path, "-y", "-i", "pipe:", "-ar", "16000", "-ac", "1", "-f", "f32le", "-acodec", "pcm_f32le", "pipe:"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    try:
        stdout, stderr = process.communicate(input=wav_data, timeout=30)
    except subprocess.TimeoutExpired:
        process.kill()
        stdout, stderr = process.communicate()
        raise ValueError(f"FFmpeg conversion timeout: {stderr.decode(errors='ignore')}")

    if process.returncode != 0:
        raise ValueError(f"FFmpeg conversion failed: {stderr.decode(errors='ignore')}")
    return stdout


def is_wav_payload(audio_data: bytes) -> bool:
    return len(audio_data) >= 12 and audio_data[0:4] == b"RIFF" and audio_data[8:12] == b"WAVE"


def extract_wav_audio(wav_data: bytes, extract_meta: Optional[Dict[str, Any]] = None) -> bytes:
    wav_info, data_offset = parse_wav_header(wav_data)
    if wav_info is None or data_offset is None:
        raise ValueError("Invalid WAV file format")

    raw_audio = wav_data[data_offset:]
    if (
        wav_info["sample_rate"] == 16000
        and wav_info["channels"] == 1
        and wav_info["audio_format"] == 1
        and wav_info["bits_per_sample"] == 16
    ):
        audio_int16 = np.frombuffer(raw_audio, dtype=np.int16)
        audio_float32 = audio_int16.astype(np.float32) / 32768.0
        if extract_meta is not None:
            extract_meta["path"] = "wav_pcm16_fastpath"
            extract_meta["input_sample_rate"] = wav_info["sample_rate"]
            extract_meta["input_channels"] = wav_info["channels"]
            extract_meta["input_bits_per_sample"] = wav_info["bits_per_sample"]
        return audio_float32.tobytes()

    if extract_meta is not None:
        extract_meta["path"] = "wav_ffmpeg_pipe"
        extract_meta["input_sample_rate"] = wav_info.get("sample_rate")
        extract_meta["input_channels"] = wav_info.get("channels")
        extract_meta["input_bits_per_sample"] = wav_info.get("bits_per_sample")
    return convert_wav_bytes_to_f32_16k_mono(wav_data)


def _with_request_rtf(timing: Dict[str, Any], total_ms: int) -> Dict[str, Any]:
    timing["request_total_ms"] = total_ms
    if "audio_duration_s" in timing and timing["audio_duration_s"]:
        try:
            audio_s = float(timing["audio_duration_s"])
            timing["request_rtf"] = round((total_ms / 1000.0) / audio_s, 3)
        except Exception:
            pass
    return timing


def _log_transcribe_timing(timing: Dict[str, Any]) -> None:
    log_asr_timing(
        "[cyan]ASR timing[/cyan] "
        f"path={timing.get('pipeline_path')}/{timing.get('extract_path')} "
        f"wav_bytes={timing.get('wav_bytes')} audio_s={timing.get('audio_duration_s')} "
        f"extract_ms={timing.get('extract_ms')} lock_wait_ms={timing.get('lock_wait_ms')} "
        f"decode_ms={timing.get('decode_ms')} model_ms={timing.get('model_transcribe_ms')} "
        f"post_ms={timing.get('postprocess_ms')} total_ms={timing.get('request_total_ms')} "
        f"rtf={timing.get('request_rtf')}"
    )


def transcribe_wav_bytes(wav_data: bytes, context: str = "") -> Dict[str, Any]:
    req_t0 = time.perf_counter()
    if not wav_data:
        raise ValueError("Empty audio payload")

    if not is_wav_payload(wav_data):
        try:
            convert_t0 = time.perf_counter()
            audio_data = convert_wav_bytes_to_f32_16k_mono(wav_data)
            convert_ms = int((time.perf_counter() - convert_t0) * 1000)
            result = transcribe_audio_data(audio_data, context=context)
            result["audio_data"] = audio_data
            result["sample_rate"] = 16000
            timing = dict(result.get("timing") or {})
            timing.update({
                "wav_bytes": len(wav_data),
                "extract_ms": convert_ms,
                "extract_path": "non_wav_ffmpeg_pipe",
                "pipeline_path": "direct",
            })
            result["timing"] = _with_request_rtf(timing, int((time.perf_counter() - req_t0) * 1000))
            _log_transcribe_timing(result["timing"])
            return result
        except Exception as error:
            if _looks_like_accelerator_error(error):
                raise _wrap_accelerator_error(error) from error
            console.print(f"[yellow]Direct audio byte conversion failed, trying FFmpeg file fallback: {error}")
            with tempfile.NamedTemporaryFile(delete=False, suffix=".bin") as tmp:
                tmp.write(wav_data)
                tmp_path = tmp.name
            try:
                convert_t0 = time.perf_counter()
                audio_data = convert_to_wav_16k_mono(tmp_path)
                convert_ms = int((time.perf_counter() - convert_t0) * 1000)
                result = transcribe_audio_data(audio_data, context=context)
                result["audio_data"] = audio_data
                result["sample_rate"] = 16000
                timing = dict(result.get("timing") or {})
                timing.update({
                    "wav_bytes": len(wav_data),
                    "extract_ms": convert_ms,
                    "extract_path": "non_wav_ffmpeg_file_fallback",
                    "pipeline_path": "fallback",
                })
                result["timing"] = _with_request_rtf(timing, int((time.perf_counter() - req_t0) * 1000))
                _log_transcribe_timing(result["timing"])
                return result
            finally:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)

    extract_meta: Dict[str, Any] = {}
    try:
        extract_t0 = time.perf_counter()
        audio_data = extract_wav_audio(wav_data, extract_meta)
        extract_ms = int((time.perf_counter() - extract_t0) * 1000)
        result = transcribe_audio_data(audio_data, context=context)
        result["audio_data"] = audio_data
        result["sample_rate"] = 16000
        timing = dict(result.get("timing") or {})
        timing.update({
            "wav_bytes": len(wav_data),
            "extract_ms": extract_ms,
            "extract_path": extract_meta.get("path", "unknown"),
            "pipeline_path": "direct",
        })
        result["timing"] = _with_request_rtf(timing, int((time.perf_counter() - req_t0) * 1000))
        _log_transcribe_timing(result["timing"])
        return result
    except Exception as error:
        if _looks_like_accelerator_error(error):
            raise _wrap_accelerator_error(error) from error
        console.print(f"[yellow]Direct WAV parsing failed, trying FFmpeg file fallback: {error}")
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
            tmp.write(wav_data)
            tmp_path = tmp.name
        try:
            convert_t0 = time.perf_counter()
            audio_data = convert_to_wav_16k_mono(tmp_path)
            convert_ms = int((time.perf_counter() - convert_t0) * 1000)
            result = transcribe_audio_data(audio_data, context=context)
            result["audio_data"] = audio_data
            result["sample_rate"] = 16000
            timing = dict(result.get("timing") or {})
            timing.update({
                "wav_bytes": len(wav_data),
                "extract_ms": convert_ms,
                "extract_path": "wav_ffmpeg_file_fallback",
                "pipeline_path": "fallback",
            })
            result["timing"] = _with_request_rtf(timing, int((time.perf_counter() - req_t0) * 1000))
            _log_transcribe_timing(result["timing"])
            return result
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
