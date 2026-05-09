import io
import os
import wave
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import numpy as np


def _patch_qwen_tts_for_4bit_deepcopy() -> bool:
    """Patch qwen-tts model init so bitsandbytes deepcopy won't fail on dict_keys."""
    from qwen_tts.core.models.modeling_qwen3_tts import Qwen3TTSForConditionalGeneration

    if getattr(Qwen3TTSForConditionalGeneration, "_capswriter_4bit_patch_applied", False):
        return False

    original_init = Qwen3TTSForConditionalGeneration.__init__

    def patched_init(self, config, *args, **kwargs):
        original_init(self, config, *args, **kwargs)
        speakers = getattr(self, "supported_speakers", None)
        if speakers is not None and not isinstance(speakers, list):
            try:
                self.supported_speakers = list(speakers)
            except Exception:
                pass
        languages = getattr(self, "supported_languages", None)
        if languages is not None and not isinstance(languages, list):
            try:
                self.supported_languages = list(languages)
            except Exception:
                pass

    Qwen3TTSForConditionalGeneration.__init__ = patched_init
    Qwen3TTSForConditionalGeneration._capswriter_4bit_patch_applied = True
    return True


def _as_float32_mono(samples) -> np.ndarray:
    arr = np.asarray(samples, dtype=np.float32)
    if arr.ndim == 1:
        return arr
    if arr.ndim == 2:
        # qwen-tts 常见输出为 [T, C]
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


class Qwen3TTSEngine:
    provider = "qwen_tts"

    def __init__(
        self,
        model_path: str,
        device: str = "cuda",
        sample_rate: int = 24000,
        attn_mode: str = "auto",
        load_in_4bit: bool = False,
        quant_backend: str = "bitsandbytes",
        gen_do_sample: bool = False,
        gen_max_new_tokens: int = 768,
        gen_temperature: float = 0.8,
        gen_top_p: float = 1.0,
    ):
        self.model_path = str(model_path)
        self.device = device
        self.sample_rate = sample_rate
        self.attn_mode = (attn_mode or "auto").strip().lower()
        self.attn_impl = "eager"
        self.init_error = ""
        self.dtype_resolved = "float32"
        self.quant_mode_resolved = "none"
        self.quant_backend = "none"
        self.quant_error = ""
        self.load_in_4bit = bool(load_in_4bit)
        self.quant_backend_requested = (quant_backend or "bitsandbytes").strip().lower()
        self.gen_do_sample = bool(gen_do_sample)
        self.gen_max_new_tokens = max(64, int(gen_max_new_tokens))
        self.gen_temperature = float(gen_temperature)
        self.gen_top_p = float(gen_top_p)
        self.supported_speakers: List[str] = []
        self._supported_speakers_lut: Dict[str, str] = {}
        self.model_type = "unknown"
        self.model_size = "unknown"
        self.supports_instruction = False

        # 由调用方决定注意力实现，默认按设备能力自动
        os.environ.setdefault("FLASH_ATTENTION_FORCE_BUILD", "TRUE")

        import torch
        from qwen_tts import Qwen3TTSModel

        local_dir = Path(self.model_path)
        if not local_dir.exists():
            raise FileNotFoundError(f"TTS model directory not found: {local_dir}")

        should_try_flash = False
        is_cuda = str(self.device).startswith("cuda") and torch.cuda.is_available()
        major = None
        if self.attn_mode == "flash":
            should_try_flash = True
        elif self.attn_mode == "eager":
            should_try_flash = False
        elif is_cuda:
            # Ampere(8.0+) 上优先 flash-attn；V100(7.0) 自动回退 eager
            try:
                idx = 0
                value = str(self.device)
                if ":" in value:
                    idx = int(value.split(":")[1])
                major, _minor = torch.cuda.get_device_capability(idx)
                should_try_flash = major >= 8
            except Exception:
                should_try_flash = False

        cuda_dtype_mode = (os.getenv("TTS_CUDA_DTYPE", "auto") or "auto").strip().lower()
        if not is_cuda:
            dtype_candidates = [torch.float32]
        elif cuda_dtype_mode == "bfloat16":
            dtype_candidates = [torch.bfloat16]
        elif cuda_dtype_mode == "float16":
            dtype_candidates = [torch.float16]
        elif cuda_dtype_mode == "float32":
            dtype_candidates = [torch.float32]
        else:
            if major is None:
                try:
                    idx = 0
                    value = str(self.device)
                    if ":" in value:
                        idx = int(value.split(":")[1])
                    major, _minor = torch.cuda.get_device_capability(idx)
                except Exception:
                    major = 0
            if major >= 8:
                # 4060/Ampere+ 默认 bfloat16，规避 float16 下的概率张量 NaN 断言
                dtype_candidates = [torch.bfloat16, torch.float16, torch.float32]
            else:
                dtype_candidates = [torch.float16, torch.float32]

        # 去重并保持顺序
        deduped_candidates = []
        for item in dtype_candidates:
            if item not in deduped_candidates:
                deduped_candidates.append(item)
        dtype_candidates = deduped_candidates

        def _dtype_name(value) -> str:
            if value is torch.bfloat16:
                return "bfloat16"
            if value is torch.float16:
                return "float16"
            if value is torch.float32:
                return "float32"
            return str(value)

        model_loaded = False
        last_error = ""

        if self.load_in_4bit and is_cuda:
            # 4bit 量化与 flash-attn 在该链路中兼容性不稳定，优先 eager 保持可用性
            should_try_flash = False
            bnb_dtype_mode = (os.getenv("TTS_BNB_COMPUTE_DTYPE", "auto") or "auto").strip().lower()
            bnb_compute_dtype = torch.bfloat16 if major and major >= 8 else torch.float16
            if bnb_dtype_mode == "float16":
                bnb_compute_dtype = torch.float16
            elif bnb_dtype_mode == "bfloat16":
                bnb_compute_dtype = torch.bfloat16
            elif bnb_dtype_mode == "float32":
                bnb_compute_dtype = torch.float32

            try:
                patch_applied = _patch_qwen_tts_for_4bit_deepcopy()
                if patch_applied:
                    print("[TTS] 4bit patch applied: supported_speakers keys->list", flush=True)
                from transformers import BitsAndBytesConfig
                if self.quant_backend_requested != "bitsandbytes":
                    raise RuntimeError(f"Unsupported quant backend: {self.quant_backend_requested}")

                bnb_config = BitsAndBytesConfig(
                    load_in_4bit=True,
                    bnb_4bit_use_double_quant=True,
                    bnb_4bit_quant_type=os.getenv("TTS_BNB_4BIT_QUANT_TYPE", "nf4"),
                    bnb_4bit_compute_dtype=bnb_compute_dtype,
                )
                self.model = Qwen3TTSModel.from_pretrained(
                    str(local_dir),
                    device_map=self.device,
                    attn_implementation="eager",
                    quantization_config=bnb_config,
                    torch_dtype=bnb_compute_dtype,
                )
                self.attn_impl = "eager"
                self.dtype_resolved = _dtype_name(bnb_compute_dtype)
                self.quant_mode_resolved = "4bit"
                self.quant_backend = "bitsandbytes"
                model_loaded = True
            except TypeError:
                # 兼容部分版本签名：无 torch_dtype
                try:
                    self.model = Qwen3TTSModel.from_pretrained(
                        str(local_dir),
                        device_map=self.device,
                        attn_implementation="eager",
                        quantization_config=bnb_config,
                    )
                    self.attn_impl = "eager"
                    self.dtype_resolved = _dtype_name(bnb_compute_dtype)
                    self.quant_mode_resolved = "4bit"
                    self.quant_backend = "bitsandbytes"
                    model_loaded = True
                except Exception as quant_exc:
                    self.quant_error = str(quant_exc)
                    last_error = f"4bit init failed: {quant_exc}"
            except Exception as quant_exc:
                self.quant_error = str(quant_exc)
                last_error = f"4bit init failed: {quant_exc}"

        if self.load_in_4bit:
            if not is_cuda:
                raise RuntimeError("4bit required but not activated: CUDA device is unavailable")
            if not model_loaded or self.quant_mode_resolved != "4bit":
                detail = self.quant_error or last_error or "unknown reason"
                raise RuntimeError(f"4bit required but not activated: {detail}")

        if not model_loaded and should_try_flash:
            for dtype in dtype_candidates:
                try:
                    self.model = Qwen3TTSModel.from_pretrained(
                        str(local_dir),
                        device_map=self.device,
                        dtype=dtype,
                        attn_implementation="flash_attention_2",
                    )
                    self.attn_impl = "flash_attention_2"
                    self.dtype_resolved = _dtype_name(dtype)
                    model_loaded = True
                    break
                except Exception as flash_exc:
                    last_error = f"{_dtype_name(dtype)} flash init failed: {flash_exc}"
            if not model_loaded and last_error:
                self.init_error = last_error

        if not model_loaded and (should_try_flash or self.attn_mode == "sdpa"):
            for dtype in dtype_candidates:
                try:
                    self.model = Qwen3TTSModel.from_pretrained(
                        str(local_dir),
                        device_map=self.device,
                        dtype=dtype,
                        attn_implementation="sdpa",
                    )
                    self.attn_impl = "sdpa"
                    self.dtype_resolved = _dtype_name(dtype)
                    model_loaded = True
                    break
                except Exception as sdpa_exc:
                    last_error = f"{_dtype_name(dtype)} sdpa init failed: {sdpa_exc}"

        if not model_loaded:
            for dtype in dtype_candidates:
                try:
                    self.model = Qwen3TTSModel.from_pretrained(
                        str(local_dir),
                        device_map=self.device,
                        dtype=dtype,
                        attn_implementation="eager",
                    )
                    self.attn_impl = "eager"
                    self.dtype_resolved = _dtype_name(dtype)
                    model_loaded = True
                    break
                except TypeError:
                    self.model = Qwen3TTSModel.from_pretrained(
                        str(local_dir),
                        device_map=self.device,
                        dtype=dtype,
                    )
                    self.attn_impl = "eager"
                    self.dtype_resolved = _dtype_name(dtype)
                    model_loaded = True
                    break
                except Exception as eager_exc:
                    last_error = f"{_dtype_name(dtype)} eager init failed: {eager_exc}"

        if not model_loaded:
            raise RuntimeError(last_error or "Failed to load Qwen3-TTS model")

        model_inner = getattr(self.model, "model", None)
        self.model_type = str(getattr(model_inner, "tts_model_type", "unknown") or "unknown")
        self.model_size = str(getattr(model_inner, "tts_model_size", "unknown") or "unknown")
        model_size_lc = self.model_size.lower()
        self.supports_instruction = (
            self.model_type == "custom_voice"
            and "0.6" not in model_size_lc
            and "0b6" not in model_size_lc
        )

        use_compile = os.getenv("TTS_USE_COMPILE", "0").strip() in ("1", "true", "True", "yes", "on")
        if use_compile and not self.load_in_4bit:
            try:
                print(f"[TTS] Compiling model with torch.compile for optimized execution...", flush=True)
                if hasattr(self.model, "talker"):
                    self.model.talker = torch.compile(self.model.talker)
                if hasattr(self.model, "speaker_encoder") and self.model.speaker_encoder is not None:
                    self.model.speaker_encoder = torch.compile(self.model.speaker_encoder)
            except Exception as e:
                print(f"[TTS] Warning: torch.compile failed or unsupported, falling back to original: {e}", flush=True)

        self._load_supported_speakers()

    def _load_supported_speakers(self) -> None:
        try:
            raw = self.model.get_supported_speakers()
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

        # 保持顺序并去重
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

        # 无法获取 speaker 列表时，保持向后兼容：优先请求值，否则 fallback。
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

        # fallback 也不可用时，自动取第一个可用 speaker，避免请求直接失败。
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

        instruction_text = (instruction or "").strip()
        gen_kwargs = {
            "text": content,
            "language": "Auto",
            "speaker": speaker,
            "speed": float(speed),
            "do_sample": self.gen_do_sample,
            "max_new_tokens": self._estimate_max_tokens(len(content)),
        }
        if instruction_text and self.supports_instruction:
            gen_kwargs["instruct"] = instruction_text
        if self.gen_do_sample:
            gen_kwargs["temperature"] = self.gen_temperature
            gen_kwargs["top_p"] = self.gen_top_p

        wavs, sr = self.model.generate_custom_voice(**gen_kwargs)
        if not wavs:
            raise RuntimeError("Qwen3-TTS returned empty audio")
        out_sr = int(sr) if sr else self.sample_rate
        return _to_wav_bytes(wavs[0], out_sr)


def create_qwen3_tts_engine(
    model_path: str,
    device: str = "cuda",
    sample_rate: int = 24000,
    attn_mode: str = "auto",
    load_in_4bit: bool = False,
    quant_backend: str = "bitsandbytes",
    gen_do_sample: bool = False,
    gen_max_new_tokens: int = 768,
    gen_temperature: float = 0.8,
    gen_top_p: float = 1.0,
) -> Qwen3TTSEngine:
    return Qwen3TTSEngine(
        model_path=model_path,
        device=device,
        sample_rate=sample_rate,
        attn_mode=attn_mode,
        load_in_4bit=load_in_4bit,
        quant_backend=quant_backend,
        gen_do_sample=gen_do_sample,
        gen_max_new_tokens=gen_max_new_tokens,
        gen_temperature=gen_temperature,
        gen_top_p=gen_top_p,
    )
