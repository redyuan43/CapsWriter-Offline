import json
import os
import threading
import time
import urllib.error
import urllib.request
from typing import Dict, Optional, Tuple

from config import TTSConfig


TTS_SERVICE_URL = os.getenv("TTS_SERVICE_URL", "http://127.0.0.1:8002").rstrip("/")

_REMOTE_ACTIVATE_LOCK = threading.Lock()
_LAST_REMOTE_ACTIVATE_AT = 0.0


def _is_loopback_service_url(url: str) -> bool:
    normalized = (url or "").strip().lower()
    return (
        not normalized
        or normalized.startswith("http://127.0.0.1:")
        or normalized.startswith("https://127.0.0.1:")
        or normalized.startswith("http://localhost:")
        or normalized.startswith("https://localhost:")
    )


def is_remote_tts_service() -> bool:
    return not _is_loopback_service_url(TTS_SERVICE_URL)


def _read_json_response(response) -> dict:
    raw = response.read().decode("utf-8")
    return json.loads(raw) if raw else {}


def _build_request(url: str, payload: Optional[dict] = None, extra_headers: Optional[dict] = None) -> urllib.request.Request:
    request_data = None
    headers = dict(extra_headers or {})
    if payload is not None:
        request_data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers.setdefault("Content-Type", "application/json")
    return urllib.request.Request(url, data=request_data, headers=headers)


def _request_json_absolute(url: str, payload: Optional[dict] = None, timeout: float = 10.0, headers: Optional[dict] = None) -> dict:
    request = _build_request(url, payload=payload, extra_headers=headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return _read_json_response(response)


def _request_json(path: str, payload: Optional[dict] = None, timeout: float = 10.0) -> dict:
    return _request_json_absolute(f"{TTS_SERVICE_URL}{path}", payload=payload, timeout=timeout)


def _request_bytes(path: str, payload: dict, timeout: float = 120.0) -> Tuple[bytes, Dict[str, str]]:
    request = _build_request(f"{TTS_SERVICE_URL}{path}", payload=payload)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read(), dict(response.headers.items())


def _build_remote_activate_headers() -> Dict[str, str]:
    headers: Dict[str, str] = {}
    token = (getattr(TTSConfig, "remote_activate_token", "") or "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _build_remote_activate_payload(reason: str) -> Dict[str, object]:
    return {
        "reason": reason,
        "service": "tts",
        "tts_service_url": TTS_SERVICE_URL,
        "tts_provider": getattr(TTSConfig, "provider", "qwen_tts"),
    }


def _wait_for_remote_tts_api(timeout_sec: float) -> dict:
    deadline = time.monotonic() + max(1.0, float(timeout_sec))
    last_error: Optional[Exception] = None
    while time.monotonic() < deadline:
        try:
            return _request_json("/api/health", timeout=3)
        except Exception as error:  # noqa: BLE001 - keep retry loop simple
            last_error = error
            time.sleep(1.0)
    raise RuntimeError(f"Remote TTS API did not become ready within {timeout_sec}s: {last_error}")


def _health_matches_requirements(health_payload: dict, *, require_loaded: bool, require_warmed: bool) -> bool:
    if not health_payload:
        return False
    loaded = bool(health_payload.get("tts_model_loaded", False))
    if require_loaded and not loaded:
        return False
    if require_warmed:
        warmed_value = health_payload.get("tts_warmed")
        # Compatibility: some remote TTS services only expose loaded/not-loaded.
        # When warmup status is absent, treat a loaded model as ready enough.
        if warmed_value is None:
            return loaded
        if not bool(warmed_value):
            return False
    return True


def _wait_for_remote_tts_health(timeout_sec: float, *, require_loaded: bool = False, require_warmed: bool = False) -> dict:
    deadline = time.monotonic() + max(1.0, float(timeout_sec))
    last_payload: dict = {}
    last_error: Optional[Exception] = None
    while time.monotonic() < deadline:
        try:
            payload = _request_json("/api/health", timeout=3)
            last_payload = payload or {}
            if _health_matches_requirements(last_payload, require_loaded=require_loaded, require_warmed=require_warmed):
                return last_payload
        except Exception as error:  # noqa: BLE001 - polling loop should preserve last transport error
            last_error = error
        time.sleep(0.5)
    if last_payload:
        return last_payload
    raise RuntimeError(f"Remote TTS health did not reach the expected state within {timeout_sec}s: {last_error}")


def _activate_remote_tts_service(reason: str) -> dict:
    activate_url = (getattr(TTSConfig, "remote_activate_url", "") or "").strip()
    if not activate_url:
        raise RuntimeError("Remote TTS activation is not configured (missing TTS_REMOTE_ACTIVATE_URL)")

    timeout_sec = max(1.0, float(getattr(TTSConfig, "remote_activate_timeout_sec", 10)))
    ready_timeout_sec = max(timeout_sec, float(getattr(TTSConfig, "remote_ready_timeout_sec", 45)))
    cooldown_sec = max(0.0, float(getattr(TTSConfig, "remote_activate_cooldown_sec", 5)))

    should_call_activate = True
    with _REMOTE_ACTIVATE_LOCK:
        global _LAST_REMOTE_ACTIVATE_AT
        now = time.monotonic()
        if _LAST_REMOTE_ACTIVATE_AT and (now - _LAST_REMOTE_ACTIVATE_AT) < cooldown_sec:
            should_call_activate = False
        else:
            _LAST_REMOTE_ACTIVATE_AT = now

    if should_call_activate:
        payload = _build_remote_activate_payload(reason)
        response_payload = _request_json_absolute(
            activate_url,
            payload=payload,
            timeout=timeout_sec,
            headers=_build_remote_activate_headers(),
        )
        if response_payload and response_payload.get("success") is False:
            raise RuntimeError(response_payload.get("error") or "Remote TTS activation request failed")

    return _wait_for_remote_tts_health(ready_timeout_sec, require_loaded=False, require_warmed=False)


def ensure_tts_service_available(reason: str, *, allow_activate: bool = True) -> dict:
    try:
        return _request_json("/api/health", timeout=3)
    except Exception as error:  # noqa: BLE001 - upstream transport errors should surface with context
        if not allow_activate or not is_remote_tts_service():
            raise
        activate_url = (getattr(TTSConfig, "remote_activate_url", "") or "").strip()
        if not activate_url:
            raise RuntimeError(
                f"Remote TTS service is unavailable and TTS_REMOTE_ACTIVATE_URL is not configured: {error}"
            ) from error
        return _activate_remote_tts_service(reason)


def query_tts_service_health() -> dict:
    base_payload = {
        "tts_provider": getattr(TTSConfig, "provider", "qwen_tts"),
        "tts_supported_speakers": [],
        "tts_supports_instruction": False,
        "tts_warmed": False,
        "tts_warmup_ms": None,
        "tts_remote_service": is_remote_tts_service(),
        "tts_remote_activation_configured": bool((getattr(TTSConfig, "remote_activate_url", "") or "").strip()),
    }
    if not getattr(TTSConfig, "enabled", True):
        return {
            "tts_model_loaded": False,
            "tts_init_error": "TTS disabled by config",
            **base_payload,
        }
    try:
        return {
            **base_payload,
            **_request_json("/api/health", timeout=3),
        }
    except Exception as error:  # noqa: BLE001 - report transport errors in status payload
        return {
            "tts_model_loaded": False,
            "tts_init_error": str(error),
            **base_payload,
        }


def ensure_tts_model_ready(reason: str, *, require_warmed: bool = True) -> dict:
    health_payload = ensure_tts_service_available(reason)
    if _health_matches_requirements(
        health_payload,
        require_loaded=True,
        require_warmed=require_warmed,
    ):
        return health_payload

    timeout_sec = max(1.0, float(getattr(TTSConfig, "remote_ready_timeout_sec", 45)))
    load_payload = _request_json(
        "/api/tts/load",
        payload={
            "wait": True,
            "require_warmed": require_warmed,
            "timeout_sec": timeout_sec,
        },
        timeout=timeout_sec + 5.0,
    )
    if load_payload.get("success") and _health_matches_requirements(
        load_payload,
        require_loaded=True,
        require_warmed=require_warmed,
    ):
        return load_payload
    return _wait_for_remote_tts_health(
        timeout_sec,
        require_loaded=True,
        require_warmed=require_warmed,
    )


def forward_tts_speak(payload: dict) -> Tuple[bytes, Dict[str, str]]:
    ensure_tts_model_ready("tts.speak", require_warmed=True)
    return _request_bytes("/api/tts/speak", payload=payload, timeout=120)


def forward_tts_plan(payload: dict) -> dict:
    ensure_tts_service_available("tts.plan")
    return _request_json("/api/tts/plan", payload=payload, timeout=10)


def forward_tts_control(action: str, payload: Optional[dict] = None) -> dict:
    normalized_action = str(action or "").strip().lower()
    request_payload = dict(payload or {})
    if normalized_action == "unload":
        try:
            ensure_tts_service_available("tts.unload", allow_activate=False)
        except Exception:
            return {"success": True, "status": "offline", "already_unloaded": True}
    else:
        ensure_tts_service_available(f"tts.{normalized_action or 'control'}")

    if normalized_action == "load":
        timeout_sec = max(1.0, float(getattr(TTSConfig, "remote_ready_timeout_sec", 45)))
        request_payload.setdefault("wait", True)
        request_payload.setdefault("require_warmed", True)
        request_payload.setdefault("timeout_sec", timeout_sec)
        response_payload = _request_json(f"/api/tts/{normalized_action}", payload=request_payload, timeout=timeout_sec + 5.0)
        if response_payload.get("success") and not _health_matches_requirements(
            response_payload,
            require_loaded=True,
            require_warmed=True,
        ):
            waited_health = _wait_for_remote_tts_health(timeout_sec, require_loaded=True, require_warmed=True)
            response_payload = {
                **response_payload,
                "status": waited_health.get("status", response_payload.get("status")),
                "tts_model_loaded": bool(waited_health.get("tts_model_loaded", False)),
                "tts_warmed": bool(waited_health.get("tts_warmed", False)),
                "tts_warmup_ms": waited_health.get("tts_warmup_ms"),
                "tts_model_load_ms": waited_health.get("tts_model_load_ms"),
            }
        return response_payload

    return _request_json(f"/api/tts/{normalized_action}", payload=request_payload, timeout=10)
