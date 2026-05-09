import time
import uuid
from urllib import error

from flask import Blueprint, Response, jsonify, request, stream_with_context

from backend.asr.remote_proxy import (
    asr_remote_enabled,
    asr_remote_fallback_to_local_enabled,
    decode_remote_error,
    encode_multipart_form,
    forward_remote_http_request,
)
from backend.asr.hotword_manager import HotwordManager
from backend.asr.training_data_writer import save_training_sample
from backend.services.runtime import ensure_service_ready, touch_service
from backend.shared.console import console
from backend.translate.service import normalize_translate_target, process_asr_text_for_translate_mode


bp = Blueprint("asr", __name__)
hotword_manager = HotwordManager()


def sse_message(payload: dict) -> str:
    import json

    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _transcribe_wav_bytes_local(audio_data: bytes, context: str = ""):
    from backend.asr.audio import transcribe_wav_bytes

    return transcribe_wav_bytes(audio_data, context=context)


def prepare_hotword_payload(hotword_text: str = "") -> dict:
    hotword_manager.refresh_if_needed()
    context, context_terms = hotword_manager.build_model_context(hotword_text)
    return {
        "context": context,
        "context_terms": context_terms,
    }


def apply_hotword_postprocess(result: dict) -> dict:
    raw_asr_text = (result.get("text") or "").strip()
    final_text, hotword_applied = hotword_manager.apply_postprocess(raw_asr_text)
    result["raw_asr_text"] = raw_asr_text
    result["text"] = final_text
    result["hotword_applied"] = hotword_applied
    return result


def save_asr_training_sample(result: dict, request_id: str, mode: str) -> None:
    try:
        sample = save_training_sample(
            audio_data=result.get("audio_data") or b"",
            text=result.get("text") or "",
            sample_rate=int(result.get("sample_rate") or 16000),
            request_id=request_id,
            mode=mode,
            duration=result.get("duration"),
            language=result.get("language"),
            confidence=result.get("confidence"),
            audio_stats=result.get("audio_stats"),
            raw_asr_text=result.get("raw_asr_text"),
            hotword_applied=result.get("hotword_applied"),
            hotword_context_terms=result.get("hotword_context_terms"),
        )
        if sample:
            console.print(f"[green4]Training sample saved[/green4] request_id={request_id} audio={sample['audio_path']}")
    except Exception as exc:
        console.print(f"[yellow]Training sample save failed: {exc}")


def transcribe_wav_with_hotwords(wav_data: bytes, mode: str, request_id: str | None = None) -> dict:
    request_id = request_id or uuid.uuid4().hex
    hotword_payload = prepare_hotword_payload(request.form.get("hotword", ""))
    result = _transcribe_wav_bytes_local(wav_data, context=hotword_payload["context"])
    result["hotword_context_terms"] = hotword_payload["context_terms"]
    result = apply_hotword_postprocess(result)
    result["request_id"] = request_id
    save_asr_training_sample(result, request_id, mode)
    return result


def asr_response_payload(result: dict, **extra) -> dict:
    payload = {
        "success": True,
        "request_id": result.get("request_id"),
        "text": result["text"],
        "raw_asr_text": result.get("raw_asr_text"),
        "hotword_applied": result.get("hotword_applied", False),
        "hotword_context_terms": result.get("hotword_context_terms", []),
        "duration": result["duration"],
        "language": result["language"],
        "confidence": result["confidence"],
        "audio_stats": result.get("audio_stats"),
    }
    payload.update(extra)
    return payload


def _proxy_current_request(path: str, *, accept: str | None = None):
    audio_items = []
    for key in request.files:
        for storage in request.files.getlist(key):
            audio_items.append(
                (
                    key,
                    storage.filename or "audio.bin",
                    storage.read(),
                    storage.mimetype or "application/octet-stream",
                )
            )
    form_items = []
    for key in request.form:
        for value in request.form.getlist(key):
            form_items.append((key, value))

    body, boundary = encode_multipart_form(form_items, audio_items)
    remote_response = forward_remote_http_request(
        path,
        body=body,
        content_type=f"multipart/form-data; boundary={boundary}",
        accept=accept,
    )

    if accept == "text/event-stream":

        def generate():
            try:
                while True:
                    chunk = remote_response.read(4096)
                    if not chunk:
                        break
                    yield chunk
            finally:
                remote_response.close()

        return Response(
            stream_with_context(generate()),
            status=getattr(remote_response, "status", 200),
            content_type=remote_response.headers.get("Content-Type", "text/event-stream"),
        )

    payload = remote_response.read()
    status_code = getattr(remote_response, "status", 200)
    content_type = remote_response.headers.get("Content-Type", "application/json; charset=utf-8")
    remote_response.close()
    return Response(payload, status=status_code, content_type=content_type)


def _run_remote_or_local(path: str, local_handler, *, accept: str | None = None):
    if not asr_remote_enabled():
        return local_handler()

    try:
        return _proxy_current_request(path, accept=accept)
    except error.HTTPError as http_error:
        status_code, payload = decode_remote_error(http_error)
        return jsonify(payload), status_code
    except Exception as proxy_error:
        if not asr_remote_fallback_to_local_enabled():
            console.print(f"[red]Remote ASR proxy error: {proxy_error}")
            return jsonify({"success": False, "error": str(proxy_error)}), 502
        console.print(f"[yellow]Remote ASR unavailable, fallback to local: {proxy_error}")
        return local_handler()


def _local_transcribe():
    ensure_service_ready("asr")
    if "audio" not in request.files:
        return jsonify({"success": False, "error": "No audio file provided"}), 400

    audio_file = request.files["audio"]
    if audio_file.filename == "":
        return jsonify({"success": False, "error": "No audio file selected"}), 400

    result = transcribe_wav_with_hotwords(audio_file.read(), "transcribe")
    touch_service("asr")
    return jsonify(asr_response_payload(result))


def _local_transcribe_and_optimize():
    ensure_service_ready("asr")
    if "audio" not in request.files:
        return jsonify({"success": False, "error": "No audio file provided"}), 400
    audio_file = request.files["audio"]
    if audio_file.filename == "":
        return jsonify({"success": False, "error": "No audio file selected"}), 400

    result = transcribe_wav_with_hotwords(audio_file.read(), "optimize")
    touch_service("asr")
    return jsonify(asr_response_payload(result, optimized_text=result["text"], enhanced_by_ai=False))


def _local_transcribe_and_translate():
    ensure_service_ready("asr")
    ensure_service_ready("translate")
    if "audio" not in request.files:
        return jsonify({"success": False, "error": "No audio file provided"}), 400

    audio_file = request.files["audio"]
    if audio_file.filename == "":
        return jsonify({"success": False, "error": "No audio file selected"}), 400

    target = normalize_translate_target(request.form.get("translate_target") or request.form.get("translation_target"))
    result = transcribe_wav_with_hotwords(audio_file.read(), "translate")
    asr_text = result["text"]
    touch_service("asr")

    processed = process_asr_text_for_translate_mode(asr_text, target)
    if processed["postprocess_mode"] in {"translate", "cleanup"} and processed["translation_success"]:
        touch_service("translate")
    elif processed["translation_error"]:
        console.print(
            f"[yellow]ASR postprocess failed, fallback to ASR text: {processed['translation_error']}"
        )

    return jsonify(
        {
            "success": True,
            "request_id": result.get("request_id"),
            "text": processed["text"],
            "translated_text": processed["translated_text"],
            "translation": processed["translated_text"],
            "asr_text": asr_text,
            "recognized_text": asr_text,
            "raw_asr_text": result.get("raw_asr_text"),
            "hotword_applied": result.get("hotword_applied", False),
            "hotword_context_terms": result.get("hotword_context_terms", []),
            "translate_target": target,
            "postprocess_mode": processed["postprocess_mode"],
            "translation_success": processed["translation_success"],
            "translation_error": processed["translation_error"],
            "duration": result["duration"],
            "language": result["language"],
            "confidence": result["confidence"],
            "enhanced_by_ai": processed["enhanced_by_ai"],
            "audio_stats": result.get("audio_stats"),
        }
    )


def _local_transcribe_and_optimize_stream():
    ensure_service_ready("asr")
    if "audio" not in request.files:
        return jsonify({"success": False, "error": "No audio file provided"}), 400

    audio_file = request.files["audio"]
    if audio_file.filename == "":
        return jsonify({"success": False, "error": "No audio file selected"}), 400

    wav_data = audio_file.read()
    optimize_mode = (request.form.get("optimize_mode") or "none").strip().lower()
    translate_target = normalize_translate_target(request.form.get("translate_target") or request.form.get("translation_target"))
    if optimize_mode == "translate":
        ensure_service_ready("translate")
    request_id = uuid.uuid4().hex

    @stream_with_context
    def generate():
        start_time = time.time()
        try:
            yield sse_message({"stage": "start", "message": "开始处理音频", "success": True, "request_id": request_id, "timing": {"elapsed_ms": int((time.time() - start_time) * 1000)}})
            yield sse_message({"stage": "asr_started", "message": "正在执行语音识别", "success": True, "request_id": request_id, "timing": {"elapsed_ms": int((time.time() - start_time) * 1000)}})

            decode_start = time.time()
            result = transcribe_wav_with_hotwords(wav_data, optimize_mode or "none", request_id=request_id)
            touch_service("asr")
            decode_ms = int((time.time() - decode_start) * 1000)
            elapsed_ms = int((time.time() - start_time) * 1000)
            yield sse_message(
                {
                    "stage": "asr_complete",
                    "success": True,
                    "request_id": request_id,
                    "text": result["text"],
                    "raw_asr_text": result.get("raw_asr_text"),
                    "hotword_applied": result.get("hotword_applied", False),
                    "hotword_context_terms": result.get("hotword_context_terms", []),
                    "duration": result["duration"],
                    "language": result["language"],
                    "confidence": result["confidence"],
                    "audio_stats": result.get("audio_stats"),
                    "timing": {"audio_duration_s": result["duration"], "decode_ms": decode_ms, "elapsed_ms": elapsed_ms},
                }
            )

            final_text = result["text"]
            enhanced_by_ai = False
            translated_text = ""
            postprocess_mode = "none"
            translation_success = True
            translation_error = None

            if optimize_mode == "translate":
                processed = process_asr_text_for_translate_mode(result["text"], translate_target)
                postprocess_mode = processed["postprocess_mode"]
                action_label = "正在执行轻度清理" if postprocess_mode == "cleanup" else "正在执行翻译"
                stage_name = "cleaning_up" if postprocess_mode == "cleanup" else "translating"
                complete_stage_name = "cleanup_complete" if postprocess_mode == "cleanup" else "translate_complete"
                yield sse_message(
                    {
                        "stage": stage_name,
                        "message": action_label,
                        "success": True,
                        "request_id": request_id,
                        "translate_target": translate_target,
                        "postprocess_mode": postprocess_mode,
                        "timing": {"elapsed_ms": int((time.time() - start_time) * 1000)},
                    }
                )
                final_text = processed["text"]
                translated_text = processed["translated_text"]
                enhanced_by_ai = processed["enhanced_by_ai"]
                translation_success = processed["translation_success"]
                translation_error = processed["translation_error"]
                if postprocess_mode in {"translate", "cleanup"} and translation_success:
                    touch_service("translate")
                elif translation_error:
                    console.print(f"[yellow]Stream postprocess failed, fallback to ASR text: {translation_error}")
                    yield sse_message(
                        {
                            "stage": complete_stage_name,
                            "success": False,
                            "request_id": request_id,
                            "text": final_text,
                            "translated_text": translated_text,
                            "translate_target": translate_target,
                            "postprocess_mode": postprocess_mode,
                            "error": translation_error,
                            "timing": {"elapsed_ms": int((time.time() - start_time) * 1000)},
                        }
                    )
                else:
                    yield sse_message(
                        {
                            "stage": complete_stage_name,
                            "success": True,
                            "request_id": request_id,
                            "text": final_text,
                            "translated_text": translated_text,
                            "translate_target": translate_target,
                            "postprocess_mode": postprocess_mode,
                            "timing": {"elapsed_ms": int((time.time() - start_time) * 1000)},
                        }
                    )

            yield sse_message(
                {
                    "stage": "done",
                    "success": True,
                    "message": "处理完成",
                    "request_id": request_id,
                    "final_text": final_text,
                    "asr_text": result["text"],
                    "raw_asr_text": result.get("raw_asr_text"),
                    "optimized_text": final_text,
                    "translated_text": translated_text if optimize_mode == "translate" else "",
                    "postprocess_mode": postprocess_mode if optimize_mode == "translate" else "none",
                    "translate_target": translate_target if optimize_mode == "translate" else None,
                    "hotword_applied": result.get("hotword_applied", False),
                    "hotword_context_terms": result.get("hotword_context_terms", []),
                    "translation_success": translation_success if optimize_mode == "translate" else None,
                    "translation_error": translation_error if optimize_mode == "translate" else None,
                    "duration": result["duration"],
                    "language": result["language"],
                    "confidence": result["confidence"],
                    "enhanced_by_ai": enhanced_by_ai,
                    "audio_stats": result.get("audio_stats"),
                    "timing": {"audio_duration_s": result["duration"], "elapsed_ms": int((time.time() - start_time) * 1000)},
                }
            )
        except Exception as stream_error:
            error_text = str(stream_error)
            if "ASR GPU inference failed and CPU fallback is disabled" in error_text:
                console.print(f"[red]Transcribe stream GPU error: {error_text}")
            else:
                console.print(f"[red]Transcribe stream error: {error_text}")
            yield sse_message({"stage": "error", "success": False, "request_id": request_id, "error": error_text, "timing": {"elapsed_ms": int((time.time() - start_time) * 1000)}})

    return Response(stream_with_context(generate()), content_type="text/event-stream")


@bp.route("/api/asr/transcribe", methods=["POST"])
def transcribe():
    try:
        return _run_remote_or_local("/api/asr/transcribe", _local_transcribe)
    except Exception as route_error:
        console.print(f"[red]Transcription error: {route_error}")
        return jsonify({"success": False, "error": str(route_error)}), 500


@bp.route("/api/llm/optimize", methods=["POST"])
def optimize_text():
    try:
        data = request.get_json()
        if not data or "text" not in data:
            return jsonify({"success": False, "error": "No text provided"}), 400
        text = data["text"]
        mode = data.get("mode", "optimize")
        return jsonify(
            {
                "success": True,
                "text": text,
                "optimized_text": text,
                "mode": mode,
                "note": "LLM optimization not configured. Original text returned.",
            }
        )
    except Exception as route_error:
        return jsonify({"success": False, "error": str(route_error)}), 500


@bp.route("/api/asr/transcribe-and-optimize", methods=["POST"])
def transcribe_and_optimize():
    try:
        return _run_remote_or_local("/api/asr/transcribe-and-optimize", _local_transcribe_and_optimize)
    except Exception as route_error:
        console.print(f"[red]Transcribe and optimize error: {route_error}")
        return jsonify({"success": False, "error": str(route_error)}), 500


@bp.route("/api/asr/transcribe-and-translate", methods=["POST"])
def transcribe_and_translate():
    try:
        return _run_remote_or_local("/api/asr/transcribe-and-translate", _local_transcribe_and_translate)
    except Exception as route_error:
        console.print(f"[red]Transcribe and translate error: {route_error}")
        return jsonify({"success": False, "error": str(route_error)}), 500


@bp.route("/api/asr/transcribe-and-optimize-stream", methods=["POST"])
def transcribe_and_optimize_stream():
    try:
        return _run_remote_or_local(
            "/api/asr/transcribe-and-optimize-stream",
            _local_transcribe_and_optimize_stream,
            accept="text/event-stream",
        )
    except Exception as route_error:
        console.print(f"[red]Transcribe and optimize stream error: {route_error}")
        return jsonify({"success": False, "error": str(route_error)}), 500
