from config import TTSConfig

from backend.tts.faster_adapter import FasterQwen3TTSEngine
from backend.tts.qwen_adapter import Qwen3TTSEngine


def create_tts_engine(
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
    provider: str | None = None,
):
    provider_name = (provider or getattr(TTSConfig, "provider", "qwen_tts") or "qwen_tts").strip().lower()

    common_kwargs = {
        "model_path": model_path,
        "device": device,
        "sample_rate": sample_rate,
        "attn_mode": attn_mode,
        "gen_do_sample": gen_do_sample,
        "gen_max_new_tokens": gen_max_new_tokens,
        "gen_temperature": gen_temperature,
        "gen_top_p": gen_top_p,
    }

    if provider_name == "faster_qwen3_tts":
        return FasterQwen3TTSEngine(**common_kwargs)

    if provider_name == "qwen_tts":
        return Qwen3TTSEngine(
            **common_kwargs,
            load_in_4bit=load_in_4bit,
            quant_backend=quant_backend,
        )

    raise ValueError(f"Unsupported TTS provider: {provider_name}")
