from flask import Blueprint, jsonify

from backend.asr.remote_proxy import (
    asr_remote_enabled,
    build_remote_asr_recognizer_status,
    build_remote_asr_service_snapshot,
)
from backend.asr.runtime import get_recognizer_status
from backend.http_api.routes.asr import hotword_manager
from backend.services.runtime import get_services_status
from backend.tts.service import query_tts_service_health
from config import ASRConfig, TTSConfig, TranslateConfig


bp = Blueprint("status", __name__)


def _get_effective_asr_snapshot():
    services = get_services_status()
    recognizer_status = get_recognizer_status()
    if asr_remote_enabled():
        services = dict(services)
        services["asr"] = build_remote_asr_service_snapshot()
        recognizer_status = build_remote_asr_recognizer_status()
    return services, recognizer_status


@bp.route("/api/health", methods=["GET"])
def health_check():
    services, recognizer_status = _get_effective_asr_snapshot()
    return jsonify(
        {
            "status": "healthy",
            "service": "CapsWriter HTTP API",
            "version": "1.0.0",
            "asr_requested_device": ASRConfig.qwen_device,
            "hotwords": hotword_manager.snapshot(),
            "services": services,
            **recognizer_status,
        }
    )


@bp.route("/api/status", methods=["GET"])
def get_status():
    tts_health = query_tts_service_health()
    services, recognizer_status = _get_effective_asr_snapshot()
    return jsonify(
        {
            "status": "ready" if recognizer_status["recognizer_ready"] else "loading",
            "engine": "qwen3",
            "device": ASRConfig.qwen_device,
            "language": ASRConfig.qwen_language,
            "hotwords": hotword_manager.snapshot(),
            "translate_enabled": getattr(TranslateConfig, "enabled", True),
            "translate_model": TranslateConfig.ollama_model,
            "text_translate_enabled": getattr(TranslateConfig, "enabled", True),
            "tts_enabled": getattr(TTSConfig, "enabled", True),
            "tts_model_loaded": bool(tts_health.get("tts_model_loaded", False)),
            "tts_provider": tts_health.get("tts_provider", getattr(TTSConfig, "provider", "qwen_tts")),
            "tts_remote_service": bool(tts_health.get("tts_remote_service", False)),
            "tts_remote_activation_configured": bool(tts_health.get("tts_remote_activation_configured", False)),
            "tts_model_id": getattr(TTSConfig, "modelscope_id", ""),
            "tts_attn_impl": tts_health.get("tts_attn_impl", "unknown"),
            "tts_dtype_resolved": tts_health.get("tts_dtype_resolved", "unknown"),
            "tts_quant_mode": tts_health.get("tts_quant_mode", "unknown"),
            "tts_quant_backend": tts_health.get("tts_quant_backend", "unknown"),
            "tts_quant_error": tts_health.get("tts_quant_error"),
            "tts_cuda_dtype_mode": tts_health.get("tts_cuda_dtype_mode", getattr(TTSConfig, "cuda_dtype", "auto")),
            "tts_load_in_4bit": tts_health.get("tts_load_in_4bit", getattr(TTSConfig, "load_in_4bit", False)),
            "tts_device_resolved": tts_health.get("tts_device", TTSConfig.device),
            "tts_init_error": tts_health.get("tts_init_error"),
            "tts_default_speaker": tts_health.get("tts_default_speaker", getattr(TTSConfig, "default_speaker", "")),
            "tts_default_instruction": tts_health.get(
                "tts_default_instruction", getattr(TTSConfig, "default_instruction", "")
            ),
            "tts_supported_speakers": tts_health.get("tts_supported_speakers", []),
            "tts_supports_instruction": bool(tts_health.get("tts_supports_instruction", False)),
            "tts_model_type": tts_health.get("tts_model_type", "unknown"),
            "tts_model_size": tts_health.get("tts_model_size", "unknown"),
            "tts_parallel_workers_target": tts_health.get("tts_parallel_workers_target"),
            "tts_parallel_workers_ready": tts_health.get("tts_parallel_workers_ready"),
            "tts_parallel_mode": tts_health.get("tts_parallel_mode"),
            "tts_parallel_degraded": tts_health.get("tts_parallel_degraded"),
            "tts_parallel_error": tts_health.get("tts_parallel_error"),
            "tts_warmed": bool(tts_health.get("tts_warmed", False)),
            "tts_warmup_ms": tts_health.get("tts_warmup_ms"),
            "services": services,
            **recognizer_status,
        }
    )
