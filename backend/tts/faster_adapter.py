import io
import os
import wave
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import numpy as np


def _as_float32_mono(samples) -> np.ndarray:
    arr = np.asarray(samples, dtype=np.float32)
    if arr.ndim == 1:
        return arr
    if arr.ndim == 2:
        if arr.shape[1] == 1:
            return arr[:, 0]
        return arr.mean(axis=1)
    return arr.reshape(-1)


def _to_wav_bytes(samples: np.ndarray, sample_rate: int) -> bytes:
    mono = _as_float32_mono(samples)
    mono = np.clip(mono, -1.0, 1.0)
    pcm16 = (mono * 32767.0).astype(np.int16)

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm16.tobytes())
    return buffer.getvalue()


class FasterQwen3TTSEngine:
    provider = "faster_qwen3_tts"

    def __init__(
        self,
        model_path: str,
        device: str = "cuda:0",
        sample_rate: int = 24000,
        attn_mode: str = "auto",
        gen_do_sample: bool = False,
        gen_max_new_tokens: int = 768,
        gen_temperature: float = 0.8,
        gen_top_p: float = 1.0,
    ):
        self.model_path = str(model_path)
        self.device = device
        self.sample_rate = sample_rate
        self.attn_mode = (attn_mode or "auto").strip().lower()
        self.attn_impl = "sdpa"
        self.init_error = ""
        self.dtype_resolved = "float32"
        self.quant_mode_resolved = "none"
        self.quant_backend = "none"
        self.quant_error = ""
        self.gen_do_sample = bool(gen_do_sample)
        self.gen_max_new_tokens = max(64, int(gen_max_new_tokens))
        self.gen_temperature = float(gen_temperature)
        self.gen_top_p = float(gen_top_p)
        self.supported_speakers: List[str] = []
        self._supported_speakers_lut: Dict[str, str] = {}
        self.model_type = "unknown"
        self.model_size = "unknown"
        self.supports_instruction = False

        local_dir = Path(self.model_path)
        if not local_dir.exists():
            raise FileNotFoundError(f"TTS model directory not found: {local_dir}")

        import torch
        from faster_qwen3_tts import FasterQwen3TTS

        if not str(device).startswith("cuda") or not torch.cuda.is_available():
            raise RuntimeError("faster-qwen3-tts requires a CUDA device")

        cuda_dtype_mode = (os.getenv("TTS_CUDA_DTYPE", "auto") or "auto").strip().lower()
        major = 0
        try:
            idx = 0
            if ":" in str(device):
                idx = int(str(device).split(":", 1)[1])
            major, _minor = torch.cuda.get_device_capability(idx)
        except Exception:
            major = 0

        dtype_name = "float32"
        if cuda_dtype_mode == "bfloat16":
            dtype_name = "bfloat16"
        elif cuda_dtype_mode == "float16":
            dtype_name = "float16"
        elif cuda_dtype_mode == "float32":
            dtype_name = "float32"
        else:
            dtype_name = "bfloat16" if major >= 8 else "float16"

        if self.attn_mode == "flash":
            self.attn_impl = "flash_attention_2"
        else:
            self.attn_impl = "sdpa"

        self.model = FasterQwen3TTS.from_pretrained(
            str(local_dir),
            device=self.device,
            dtype=dtype_name,
            attn_implementation=self.attn_impl,
        )
        self.dtype_resolved = dtype_name
        self.sample_rate = int(getattr(self.model, "sample_rate", sample_rate) or sample_rate)

        model_inner = getattr(self.model, "model", None)
        self.model_type = str(getattr(getattr(model_inner, "model", None), "tts_model_type", "unknown") or "unknown")
        self.model_size = str(getattr(getattr(model_inner, "model", None), "tts_model_size", "unknown") or "unknown")
        model_size_lc = self.model_size.lower()
        self.supports_instruction = (
            self.model_type == "custom_voice"
            and "0.6" not in model_size_lc
            and "0b6" not in model_size_lc
        )

        self._load_supported_speakers()

    def _load_supported_speakers(self) -> None:
        try:
            raw = self.model.model.get_supported_speakers()
        except Exception:
            self.supported_speakers = []
            self._supported_speakers_lut = {}
            return

        speakers: List[str] = []
        if isinstance(raw, dict):
            candidates = raw.keys()
        elif isinstance(raw, (list, tuple, set)):
            candidates = raw
        else:
            candidates = []

        for item in candidates:
            value = str(item).strip()
            if value:
                speakers.append(value)

        deduped: List[str] = []
        seen: Set[str] = set()
        for speaker in speakers:
            key = speaker.lower()
            if key in seen:
                continue
            seen.add(key)
            deduped.append(speaker)

        self.supported_speakers = deduped
        self._supported_speakers_lut = {speaker.lower(): speaker for speaker in deduped}

    def resolve_speaker(self, requested: Optional[str], fallback: Optional[str]) -> Tuple[Optional[str], bool]:
        requested_value = (requested or "").strip()
        fallback_value = (fallback or "").strip()

        if not self._supported_speakers_lut:
            resolved = requested_value or fallback_value or None
            return resolved, False

        if requested_value:
            matched = self._supported_speakers_lut.get(requested_value.lower())
            if matched:
                return matched, False

        if fallback_value:
            matched = self._supported_speakers_lut.get(fallback_value.lower())
            if matched:
                return matched, bool(requested_value)

        resolved = self.supported_speakers[0] if self.supported_speakers else None
        return resolved, bool(requested_value)

    def _estimate_max_tokens(self, text_len: int) -> int:
        if text_len <= 20:
            return min(self.gen_max_new_tokens, 384)
        if text_len <= 60:
            return min(self.gen_max_new_tokens, 512)
        return self.gen_max_new_tokens

    def synthesize_wav_bytes(
        self,
        text: str,
        speaker: Optional[str] = None,
        speed: float = 1.0,
        instruction: Optional[str] = None,
    ) -> bytes:
        content = (text or "").strip()
        if not content:
            raise ValueError("Text is empty")

        if not speaker:
            raise ValueError("Speaker is required for custom voice TTS")

        instruction_text = (instruction or "").strip()
        gen_kwargs = {
            "text": content,
            "language": "Auto",
            "speaker": speaker,
            "max_new_tokens": self._estimate_max_tokens(len(content)),
            "do_sample": self.gen_do_sample,
        }
        if self.supports_instruction and instruction_text:
            gen_kwargs["instruct"] = instruction_text
        if self.gen_do_sample:
            gen_kwargs["temperature"] = self.gen_temperature
            gen_kwargs["top_p"] = self.gen_top_p

        audio_list, sr = self.model.generate_custom_voice(**gen_kwargs)
        if not audio_list:
            raise RuntimeError("faster-qwen3-tts returned empty audio")

        # faster-qwen3-tts custom voice path currently does not expose speed control.
        _ = speed

        out_sr = int(sr) if sr else self.sample_rate
        return _to_wav_bytes(audio_list[0], out_sr)
