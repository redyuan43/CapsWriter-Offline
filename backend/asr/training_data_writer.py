import json
import re
import threading
import time
import wave
from pathlib import Path
from typing import Any, Optional

import numpy as np

from config import TrainingDataConfig


_write_lock = threading.Lock()


def _sanitize_filename_part(value: str, max_len: int) -> str:
    text = (value or "").strip().replace("\n", " ").replace("\r", " ")
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r'[\\/:"*?<>|]', " ", text)
    text = text[: max(0, max_len)].strip()
    return text or "empty"


def _write_wav(path: Path, samples: np.ndarray, sample_rate: int) -> None:
    clipped = np.clip(samples, -1.0, 1.0)
    pcm = (clipped * 32767).astype("<i2")
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(pcm.tobytes())


def _append_daily_markdown(root_dir: Path, created_at: float, audio_path: Path, text: str) -> None:
    local_time = time.localtime(created_at)
    day_path = root_dir / time.strftime("%Y", local_time) / time.strftime("%m", local_time) / f"{time.strftime('%d', local_time)}.md"
    if not day_path.exists():
        day_path.write_text("# ASR 训练数据\n\n", encoding="utf-8")

    time_hms = time.strftime("%H:%M:%S", local_time)
    rel_audio = audio_path.relative_to(day_path.parent).as_posix().replace(" ", "%20")
    with day_path.open("a", encoding="utf-8") as file:
        file.write(f"[{time_hms}]({rel_audio}) {text}\n\n")


def _append_metadata(root_dir: Path, metadata: dict[str, Any]) -> None:
    metadata_path = root_dir / "metadata.jsonl"
    with metadata_path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(metadata, ensure_ascii=False, sort_keys=True) + "\n")


def save_training_sample(
    *,
    audio_data: bytes,
    text: str,
    sample_rate: int = 16000,
    request_id: Optional[str] = None,
    mode: str = "transcribe",
    duration: Optional[float] = None,
    language: Optional[str] = None,
    confidence: Optional[float] = None,
    audio_stats: Optional[dict[str, Any]] = None,
    raw_asr_text: Optional[str] = None,
    hotword_applied: Optional[bool] = None,
    hotword_context_terms: Optional[list[str]] = None,
) -> Optional[dict[str, str]]:
    if not getattr(TrainingDataConfig, "enabled", True):
        return None

    label = (text or "").strip()
    if not label or not audio_data:
        return None

    samples = np.frombuffer(audio_data, dtype=np.float32)
    if samples.size == 0:
        return None

    created_at = time.time()
    local_time = time.localtime(created_at)
    root_dir = Path(TrainingDataConfig.output_dir)
    month_dir = root_dir / time.strftime("%Y", local_time) / time.strftime("%m", local_time)
    assets_dir = month_dir / "assets"

    suffix_id = (request_id or "").strip()[:8] or f"{int(created_at * 1000) % 100000000:08d}"
    time_part = time.strftime("%Y%m%d-%H%M%S", local_time)
    text_part = _sanitize_filename_part(label, getattr(TrainingDataConfig, "audio_name_len", 20))
    stem = f"({time_part}){text_part}-{suffix_id}"
    audio_path = assets_dir / f"{stem}.wav"
    text_path = assets_dir / f"{stem}.txt"

    metadata = {
        "request_id": request_id,
        "mode": mode,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z", local_time),
        "audio_path": audio_path.relative_to(root_dir).as_posix(),
        "text_path": text_path.relative_to(root_dir).as_posix(),
        "text": label,
        "sample_rate": sample_rate,
        "duration": duration,
        "language": language,
        "confidence": confidence,
        "audio_stats": audio_stats or {},
        "raw_asr_text": raw_asr_text,
        "hotword_applied": hotword_applied,
        "hotword_context_terms": hotword_context_terms or [],
    }

    with _write_lock:
        assets_dir.mkdir(parents=True, exist_ok=True)
        _write_wav(audio_path, samples, sample_rate)
        text_path.write_text(label + "\n", encoding="utf-8")
        _append_daily_markdown(root_dir, created_at, audio_path, label)
        _append_metadata(root_dir, metadata)

    return {
        "audio_path": str(audio_path),
        "text_path": str(text_path),
        "metadata_path": str(root_dir / "metadata.jsonl"),
    }
