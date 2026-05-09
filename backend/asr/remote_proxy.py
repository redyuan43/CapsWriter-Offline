import json
import uuid
from typing import Iterable, Tuple
from urllib import error, request

from config import ASRConfig


def asr_remote_enabled() -> bool:
    return bool(getattr(ASRConfig, "remote_enabled", False) and getattr(ASRConfig, "remote_base_url", ""))


def asr_remote_fallback_to_local_enabled() -> bool:
    return bool(getattr(ASRConfig, "remote_fallback_to_local", True))


def get_asr_remote_base_url() -> str:
    return str(getattr(ASRConfig, "remote_base_url", "") or "").rstrip("/")


def get_asr_remote_timeout_sec() -> float:
    return float(getattr(ASRConfig, "remote_timeout_sec", 120) or 120)


def get_asr_remote_health_url() -> str:
    base = get_asr_remote_base_url()
    return f"{base}/api/health" if base else ""


def build_remote_asr_service_snapshot() -> dict:
    return {
        "name": "asr",
        "enabled": True,
        "managed": False,
        "status": "ready",
        "loaded": True,
        "last_used_at": None,
        "idle_timeout_sec": 0,
        "error": None,
        "capabilities": {
            "supports_explicit_unload": False,
        },
    }


def build_remote_asr_recognizer_status() -> dict:
    return {
        "recognizer_ready": True,
        "asr_actual_device": "remote",
        "asr_using_cuda": False,
        "asr_cuda_fallback": False,
        "asr_gpu_name": None,
        "asr_attn_impl": "remote",
        "asr_load_dtype": "remote",
        "model_loaded": True,
        "asr_remote_service": True,
        "asr_remote_base_url": get_asr_remote_base_url(),
    }


def encode_multipart_form(form_items: Iterable[Tuple[str, str]], file_items: Iterable[Tuple[str, str, bytes, str]]) -> Tuple[bytes, str]:
    boundary = f"capswriter-{uuid.uuid4().hex}"
    chunks = []

    for key, value in form_items:
        chunks.extend(
            [
                f"--{boundary}\r\n".encode("utf-8"),
                f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode("utf-8"),
                str(value).encode("utf-8"),
                b"\r\n",
            ]
        )

    for key, filename, payload, content_type in file_items:
        safe_filename = filename or "blob"
        mime = content_type or "application/octet-stream"
        chunks.extend(
            [
                f"--{boundary}\r\n".encode("utf-8"),
                f'Content-Disposition: form-data; name="{key}"; filename="{safe_filename}"\r\n'.encode("utf-8"),
                f"Content-Type: {mime}\r\n\r\n".encode("utf-8"),
                payload,
                b"\r\n",
            ]
        )

    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), boundary


def forward_remote_http_request(
    path: str,
    *,
    method: str = "POST",
    body: bytes | None = None,
    content_type: str | None = None,
    accept: str | None = None,
):
    base = get_asr_remote_base_url()
    if not base:
        raise RuntimeError("ASR_REMOTE_BASE_URL is not configured")

    headers = {}
    if content_type:
        headers["Content-Type"] = content_type
    if accept:
        headers["Accept"] = accept

    remote_request = request.Request(
        url=f"{base}{path}",
        data=body,
        headers=headers,
        method=method.upper(),
    )
    return request.urlopen(remote_request, timeout=get_asr_remote_timeout_sec())


def decode_remote_error(http_error: error.HTTPError) -> Tuple[int, dict]:
    try:
        payload = http_error.read()
    except Exception:
        payload = b""
    if payload:
        try:
            return http_error.code, json.loads(payload.decode("utf-8"))
        except Exception:
            return http_error.code, {"success": False, "error": payload.decode("utf-8", errors="replace")}
    return http_error.code, {"success": False, "error": http_error.reason}
