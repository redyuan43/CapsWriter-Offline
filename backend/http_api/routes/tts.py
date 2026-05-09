import time

from flask import Blueprint, Response, jsonify, request

from backend.shared.console import console
from backend.tts.service import forward_tts_control, forward_tts_plan, forward_tts_speak
from config import TTSConfig


bp = Blueprint("tts", __name__)


@bp.route("/api/tts/speak", methods=["POST"])
def tts_speak():
    req_t0 = time.perf_counter()
    trace_id = ""
    try:
        if not getattr(TTSConfig, "enabled", True):
            return jsonify({"success": False, "error": "TTS is disabled in config"}), 503

        data = request.get_json(silent=True) or {}
        trace_id = (data.get("trace_id") or "").strip() if isinstance(data.get("trace_id"), str) else ""
        text = (data.get("text") or "").strip()
        if not text:
            return jsonify({"success": False, "error": "No text provided"}), 400

        speed_raw = data.get("speed", 1.0)
        try:
            speed = float(speed_raw)
        except (TypeError, ValueError):
            speed = 1.0

        console.print(
            f"[cyan]TTS speak request[/cyan] trace_id={trace_id or '-'} "
            f"text_len={len(text)} speaker={data.get('speaker')} speed={speed} "
            f"instruction={'yes' if isinstance(data.get('instruction'), str) and data.get('instruction').strip() else 'no'}"
        )
        wav_bytes, tts_resp_headers = forward_tts_speak(
            {
                "text": text,
                "speaker": data.get("speaker"),
                "instruction": data.get("instruction") if isinstance(data.get("instruction"), str) else "",
                "speed": speed,
                "trace_id": trace_id or None,
            }
        )
        total_ms = int((time.perf_counter() - req_t0) * 1000)
        console.print(
            f"[cyan]TTS speak success[/cyan] trace_id={trace_id or '-'} bytes={len(wav_bytes)} "
            f"worker={tts_resp_headers.get('X-TTS-Worker-Id')} total_ms={total_ms}"
        )
        response_headers = {"Content-Type": "audio/wav", "Cache-Control": "no-store"}
        if tts_resp_headers.get("X-TTS-Worker-Id"):
            response_headers["X-TTS-Worker-Id"] = tts_resp_headers.get("X-TTS-Worker-Id")
        if tts_resp_headers.get("X-TTS-Trace-Id"):
            response_headers["X-TTS-Trace-Id"] = tts_resp_headers.get("X-TTS-Trace-Id")
        return Response(wav_bytes, mimetype="audio/wav", headers=response_headers)
    except Exception as error:
        total_ms = int((time.perf_counter() - req_t0) * 1000)
        console.print(f"[red]TTS error[/red] trace_id={trace_id or '-'} total_ms={total_ms} error={error}")
        return jsonify({"success": False, "error": str(error)}), 500


@bp.route("/api/tts/load", methods=["POST"])
def tts_load():
    try:
        if not getattr(TTSConfig, "enabled", True):
            return jsonify({"success": False, "error": "TTS is disabled in config"}), 503
        payload = forward_tts_control("load", request.get_json(silent=True) or {})
        return jsonify(payload), (200 if payload.get("success") else 503)
    except Exception as error:
        console.print(f"[red]TTS load control error: {error}")
        return jsonify({"success": False, "error": str(error)}), 500


@bp.route("/api/tts/unload", methods=["POST"])
def tts_unload():
    try:
        if not getattr(TTSConfig, "enabled", True):
            return jsonify({"success": False, "error": "TTS is disabled in config"}), 503
        payload = forward_tts_control("unload", request.get_json(silent=True) or {})
        return jsonify(payload), (200 if payload.get("success") else 409)
    except Exception as error:
        console.print(f"[red]TTS unload control error: {error}")
        return jsonify({"success": False, "error": str(error)}), 500


@bp.route("/api/tts/plan", methods=["POST"])
def tts_plan():
    req_t0 = time.perf_counter()
    trace_id = ""
    try:
        if not getattr(TTSConfig, "enabled", True):
            return jsonify({"success": False, "error": "TTS is disabled in config"}), 503

        data = request.get_json(silent=True) or {}
        trace_id = (data.get("trace_id") or "").strip() if isinstance(data.get("trace_id"), str) else ""
        text = (data.get("text") or "").strip()
        if not text:
            return jsonify({"success": False, "error": "No text provided"}), 400

        payload = {"text": text, "trace_id": trace_id or None}
        if data.get("max_chars_per_chunk") is not None:
            payload["max_chars_per_chunk"] = data.get("max_chars_per_chunk")
        if data.get("lang_hint") is not None:
            payload["lang_hint"] = data.get("lang_hint")

        console.print(
            f"[cyan]TTS plan request[/cyan] trace_id={trace_id or '-'} text_len={len(text)} "
            f"max_chars={payload.get('max_chars_per_chunk')}"
        )
        plan_payload = forward_tts_plan(payload)
        total_ms = int((time.perf_counter() - req_t0) * 1000)
        console.print(
            f"[cyan]TTS plan success[/cyan] trace_id={trace_id or '-'} chunks={plan_payload.get('total_chunks')} total_ms={total_ms}"
        )
        return jsonify(plan_payload)
    except Exception as error:
        total_ms = int((time.perf_counter() - req_t0) * 1000)
        console.print(f"[red]TTS plan error[/red] trace_id={trace_id or '-'} total_ms={total_ms} error={error}")
        return jsonify({"success": False, "error": str(error)}), 500
