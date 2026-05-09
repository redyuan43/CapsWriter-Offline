from dataclasses import dataclass, field
from typing import List, Optional
import os
import time
import platform

from config import ASRConfig

# 禁用 FlashAttention (需要 Ampere GPU 或更新)
os.environ['FLASH_ATTENTION_FORCE_BUILD'] = 'FALSE'

import numpy as np


def _normalize_device_alias(device: str) -> str:
    if not isinstance(device, str):
        return device
    value = device.strip()
    lower = value.lower()
    if lower == "rocm":
        return "cuda"
    if lower.startswith("rocm:"):
        return "cuda:" + value.split(":", 1)[1]
    return value


def _parse_cuda_index(device: str) -> Optional[int]:
    if not isinstance(device, str):
        return None
    value = _normalize_device_alias(device).strip().lower()
    if not value.startswith("cuda:"):
        return None
    _, _, idx = value.partition(":")
    try:
        parsed = int(idx)
        return parsed if parsed >= 0 else None
    except (TypeError, ValueError):
        return None


def _select_cuda_index(device: str) -> Optional[int]:
    override = os.environ.get("QWEN_CUDA_DEVICE")
    if override:
        try:
            idx = int(override)
            if idx >= 0:
                return idx
        except ValueError:
            pass

    explicit_idx = _parse_cuda_index(device)
    if explicit_idx is not None:
        return explicit_idx

    try:
        import torch
        if not torch.cuda.is_available():
            return None

        count = torch.cuda.device_count()
        if count <= 0:
            return None

        best_ampere = None
        best_ampere_cc = -1
        best_ampere_mem = -1

        best_any = 0
        best_any_cc = -1
        best_any_mem = -1

        for idx in range(count):
            props = torch.cuda.get_device_properties(idx)
            cc = props.major * 10 + props.minor
            mem = int(props.total_memory)

            if cc > best_any_cc or (cc == best_any_cc and mem > best_any_mem):
                best_any = idx
                best_any_cc = cc
                best_any_mem = mem

            if props.major >= 8 and (cc > best_ampere_cc or (cc == best_ampere_cc and mem > best_ampere_mem)):
                best_ampere = idx
                best_ampere_cc = cc
                best_ampere_mem = mem

        if best_ampere is not None:
            return best_ampere
        return best_any
    except Exception:
        return 0


def _normalize_dtype(value: Optional[str]) -> str:
    if not isinstance(value, str):
        return "auto"
    normalized = value.strip().lower()
    aliases = {
        "fp16": "float16",
        "half": "float16",
        "bf16": "bfloat16",
        "fp32": "float32",
        "float": "float32",
    }
    return aliases.get(normalized, normalized or "auto")


def _resolve_load_dtype(normalized_device: object, cuda_idx: Optional[int], torch_module) -> str:
    override = _normalize_dtype(os.environ.get("QWEN_ASR_DTYPE"))
    if override != "auto":
        return override

    if platform.machine().lower() in ("aarch64", "arm64"):
        return "float16"

    if not isinstance(normalized_device, str) or not normalized_device.lower().startswith("cuda"):
        return "auto"

    if cuda_idx is None or torch_module is None:
        return "auto"

    try:
        props = torch_module.cuda.get_device_properties(cuda_idx)
        # V100/Volta 等 Ampere 之前的卡对 BF16 支持不足，强制退回 FP16。
        if int(props.major) < 8:
            return "float16"
    except Exception:
        return "auto"

    return "auto"


def _force_eager_attention(hf_model) -> None:
    # qwen-asr 的 config 有多层（root/thinker/text/audio），逐层强制 eager，避免被自动切到 flash_attention_2
    config_chain = []
    root_cfg = getattr(hf_model, "config", None)
    if root_cfg is not None:
        config_chain.append(root_cfg)
        thinker_cfg = getattr(root_cfg, "thinker_config", None)
        if thinker_cfg is not None:
            config_chain.append(thinker_cfg)
            text_cfg = getattr(thinker_cfg, "text_config", None)
            audio_cfg = getattr(thinker_cfg, "audio_config", None)
            if text_cfg is not None:
                config_chain.append(text_cfg)
            if audio_cfg is not None:
                config_chain.append(audio_cfg)

    for cfg in config_chain:
        setattr(cfg, "_attn_implementation", "eager")
        setattr(cfg, "_attn_implementation_autoset", True)

    for module in hf_model.modules():
        module_cfg = getattr(module, "config", None)
        if module_cfg is not None and hasattr(module_cfg, "_attn_implementation"):
            setattr(module_cfg, "_attn_implementation", "eager")


def _disable_transformers_cuda_warmup_for_jetson() -> None:
    if platform.machine().lower() not in ("aarch64", "arm64"):
        return
    try:
        import transformers.modeling_utils as modeling_utils
        if getattr(modeling_utils, "_capswriter_warmup_patched", False):
            return

        def _no_warmup(*_args, **_kwargs):
            return None

        modeling_utils.caching_allocator_warmup = _no_warmup
        modeling_utils._capswriter_warmup_patched = True
        print("[Qwen3-ASR] disabled transformers caching allocator warmup on Jetson")
    except Exception:
        return


@dataclass
class ASRResult:
    text: str
    tokens: List[str]
    timestamps: List[float]


@dataclass
class ASRStream:
    result: ASRResult = field(default_factory=lambda: ASRResult(text='', tokens=[], timestamps=[]))
    _samples: np.ndarray = field(default_factory=lambda: np.array([], dtype=np.float32))
    _sample_rate: int = 16000
    _debug_timing: dict = field(default_factory=dict)
    context: str = ''

    def accept_waveform(self, sample_rate: int, samples: np.ndarray):
        self._sample_rate = sample_rate
        if len(self._samples) > 0:
            self._samples = np.concatenate([self._samples, samples])
        else:
            self._samples = samples


class Qwen3ASRRecognizer:
    def __init__(self, model_name: str, device: str = 'cuda', language: Optional[str] = None):
        # 禁用 FlashAttention (兼容旧 GPU 如 V100)
        os.environ['FLASH_ATTENTION_FORCE_BUILD'] = 'FALSE'
        _disable_transformers_cuda_warmup_for_jetson()

        from qwen_asr import Qwen3ASRModel
        requested_device = device
        normalized_device = _normalize_device_alias(device) if isinstance(device, str) else device
        self.requested_device = requested_device
        self.actual_device = "cpu"
        self.using_cuda = False
        self.cuda_fallback = False
        self.gpu_name = ""
        self.attn_impl = "eager"
        self.load_dtype = "auto"
        self.torch_cuda_available = False
        self.torch_cuda_device_count = 0

        try:
            import torch
            self.torch_cuda_available = bool(torch.cuda.is_available())
            self.torch_cuda_device_count = int(torch.cuda.device_count()) if self.torch_cuda_available else 0
        except Exception:
            torch = None

        device_map = {"": "cpu"}
        load_dtype = "auto"
        if isinstance(normalized_device, str) and normalized_device.lower().startswith("cuda"):
            cuda_idx = _select_cuda_index(normalized_device)
            load_dtype = _resolve_load_dtype(normalized_device, cuda_idx, torch)
            if cuda_idx is not None:
                device_map = f"cuda:{cuda_idx}"
                self.actual_device = device_map
                self.using_cuda = True
                if torch is not None:
                    try:
                        self.gpu_name = str(torch.cuda.get_device_name(cuda_idx))
                    except Exception:
                        self.gpu_name = ""
                backend_name = "cuda"
                if torch is not None and getattr(torch.version, "hip", None):
                    backend_name = "rocm"
                print(
                    f"[Qwen3-ASR] using {backend_name.upper()} device {cuda_idx} "
                    f"(requested={requested_device}, normalized={normalized_device}, dtype={load_dtype})"
                )
            else:
                if ASRConfig.require_accel:
                    raise RuntimeError(
                        "ASR accelerator is required but no ROCm/CUDA device is available "
                        f"(requested={requested_device}, normalized={normalized_device})"
                    )
                self.cuda_fallback = True
                print(
                    f"[Qwen3-ASR] GPU requested but unavailable, falling back to CPU "
                    f"(requested={requested_device}, normalized={normalized_device})"
                )
        elif isinstance(normalized_device, str):
            self.actual_device = normalized_device.lower()

        self.load_dtype = load_dtype

        # 始终优先 eager，兼容 V100/多卡混合环境
        try:
            self.model = Qwen3ASRModel.from_pretrained(
                model_name,
                dtype=load_dtype,
                device_map=device_map,
                attn_implementation="eager",
                low_cpu_mem_usage=True,
            )
        except TypeError:
            try:
                self.model = Qwen3ASRModel.from_pretrained(
                    model_name,
                    dtype=load_dtype,
                    device_map=device_map,
                    low_cpu_mem_usage=True,
                )
            except TypeError:
                # 旧版本 qwen-asr 不支持 attn_implementation / low_cpu_mem_usage 参数
                self.model = Qwen3ASRModel.from_pretrained(
                    model_name,
                    dtype=load_dtype,
                    device_map=device_map,
                )

        # 二次兜底：强制所有层都用 eager，防止内部配置被自动改回 flash_attention_2
        _force_eager_attention(self.model.model)
        
        self.device = normalized_device
        self.language = language
        self.sample_rate = 16000

    def create_stream(self) -> ASRStream:
        return ASRStream(
            result=ASRResult(text='', tokens=[], timestamps=[]),
            _samples=np.array([], dtype=np.float32),
            _sample_rate=self.sample_rate
        )

    def accept_waveform(self, sample_rate: int, samples: np.ndarray, stream: ASRStream = None):
        if stream is None:
            stream = self.create_stream()
        stream._sample_rate = sample_rate
        stream._samples = np.concatenate([stream._samples, samples]) if len(stream._samples) > 0 else samples
        return stream

    def decode_stream(self, stream: ASRStream, context: str = ''):
        if len(stream._samples) == 0:
            return

        audio_duration_s = 0.0
        if stream._sample_rate:
            audio_duration_s = float(len(stream._samples)) / float(stream._sample_rate)
        context_value = context if isinstance(context, str) else ''
        if not context_value:
            context_value = getattr(stream, 'context', '') or ''

        model_t0 = time.perf_counter()
        try:
            results = self.model.transcribe(
                audio=[(stream._samples, stream._sample_rate)],
                context=context_value,
                language=self.language
            )
        except TypeError as exc:
            if "context" not in str(exc):
                raise
            results = self.model.transcribe(
                audio=[(stream._samples, stream._sample_rate)],
                language=self.language
            )
        model_ms = int((time.perf_counter() - model_t0) * 1000)

        parse_t0 = time.perf_counter()
        if results and len(results) > 0:
            result = results[0]
            text = result.text
            
            if result.time_stamps and hasattr(result.time_stamps, 'items'):
                tokens = [item.text for item in result.time_stamps.items if hasattr(item, 'text')]
                timestamps = [item.start_time for item in result.time_stamps.items if hasattr(item, 'start_time')]
            else:
                tokens = list(text)
                duration = len(stream._samples) / stream._sample_rate
                if len(tokens) > 0:
                    timestamps = [i * duration / len(tokens) for i in range(len(tokens))]
                else:
                    timestamps = []
            
            stream.result = ASRResult(text=text, tokens=tokens, timestamps=timestamps)
        parse_ms = int((time.perf_counter() - parse_t0) * 1000)

        debug_timing = {
            'audio_duration_s': round(audio_duration_s, 3),
            'model_transcribe_ms': model_ms,
            'result_parse_ms': parse_ms,
        }
        if audio_duration_s > 0:
            debug_timing['model_rtf'] = round((model_ms / 1000.0) / audio_duration_s, 3)

        try:
            import torch
            if torch.cuda.is_available():
                idx = _select_cuda_index(self.device if isinstance(self.device, str) else "cuda")
                if idx is None:
                    idx = 0
                with torch.cuda.device(idx):
                    debug_timing['cuda_mem_alloc_mb'] = round(torch.cuda.memory_allocated(idx) / (1024 * 1024), 1)
                    debug_timing['cuda_mem_reserved_mb'] = round(torch.cuda.memory_reserved(idx) / (1024 * 1024), 1)
        except Exception:
            pass

        stream._debug_timing = debug_timing

        if os.getenv('ASR_TIMING_LOG', '1').strip().lower() not in {'0', 'false', 'no', 'off'}:
            parts = [
                f"audio_s={debug_timing.get('audio_duration_s', 0):.3f}",
                f"model_ms={model_ms}",
                f"parse_ms={parse_ms}",
            ]
            if 'model_rtf' in debug_timing:
                parts.append(f"model_rtf={debug_timing['model_rtf']}")
            if 'cuda_mem_alloc_mb' in debug_timing:
                parts.append(f"gpu_mem_alloc_mb={debug_timing['cuda_mem_alloc_mb']}")
            if 'cuda_mem_reserved_mb' in debug_timing:
                parts.append(f"gpu_mem_reserved_mb={debug_timing['cuda_mem_reserved_mb']}")
            print("[Qwen3-ASR] decode timing " + " ".join(parts))

    @property
    def result(self):
        return None


def create_qwen3_recognizer(model_name: str, device: str = 'cuda', language: Optional[str] = None) -> Qwen3ASRRecognizer:
    return Qwen3ASRRecognizer(model_name=model_name, device=device, language=language)
