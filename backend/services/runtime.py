from typing import Dict, Optional

from config import ASRConfig, TTSConfig, TranslateConfig

from backend.asr.runtime import init_recognizer_sync, unload_recognizer_sync
from backend.services.registry import ManagedService, ServiceRegistry
from backend.translate.service import release_translate_service_sync, warm_translate_service_sync
from backend.tts.service import forward_tts_control


service_registry: Optional[ServiceRegistry] = None


def build_service_registry() -> ServiceRegistry:
    return ServiceRegistry(
        {
            "asr": ManagedService(
                name="asr",
                enabled_getter=lambda: getattr(ASRConfig, "enabled", True),
                load_fn=init_recognizer_sync,
                unload_fn=unload_recognizer_sync,
                idle_timeout_sec=getattr(ASRConfig, "idle_timeout_sec", 0),
            ),
            "translate": ManagedService(
                name="translate",
                enabled_getter=lambda: getattr(TranslateConfig, "enabled", True),
                load_fn=warm_translate_service_sync,
                unload_fn=release_translate_service_sync,
                idle_timeout_sec=getattr(TranslateConfig, "idle_timeout_sec", 0),
            ),
            "tts": ManagedService(
                name="tts",
                enabled_getter=lambda: getattr(TTSConfig, "enabled", True),
                load_fn=lambda: forward_tts_control("load", {}),
                unload_fn=lambda: forward_tts_control("unload", {}),
                idle_timeout_sec=getattr(TTSConfig, "idle_timeout_sec", 0),
            ),
        }
    )


def get_service_registry() -> ServiceRegistry:
    global service_registry
    if service_registry is None:
        service_registry = build_service_registry()
    return service_registry


def touch_service(name: str) -> None:
    get_service_registry().get(name).touch()


def ensure_service_ready(name: str) -> Dict[str, object]:
    return get_service_registry().get(name).ensure_loaded()


def unload_service(name: str, reason: str = "manual", force: bool = False) -> Dict[str, object]:
    return get_service_registry().get(name).unload(reason=reason, force=force)


def get_services_status() -> Dict[str, Dict[str, object]]:
    return get_service_registry().snapshot()
