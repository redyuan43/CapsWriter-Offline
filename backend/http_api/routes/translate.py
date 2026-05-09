import time

from flask import Blueprint, jsonify, request

from backend.services.runtime import ensure_service_ready, touch_service
from backend.shared.console import console
from backend.translate.service import normalize_translate_target, translate_text_with_ollama


bp = Blueprint("translate", __name__)


@bp.route("/api/text/translate", methods=["POST"])
def translate_text():
    try:
        ensure_service_ready("translate")
        data = request.get_json(silent=True) or {}
        trace_id = (data.get("trace_id") or "").strip() if isinstance(data.get("trace_id"), str) else ""
        source_text = (data.get("text") or "").strip()
        if not source_text:
            return jsonify({"success": False, "error": "No text provided"}), 400

        target = normalize_translate_target(data.get("target"))
        t0 = time.perf_counter()
        translated_text = source_text
        fallback = False
        error_message = None
        try:
            translated_text = translate_text_with_ollama(source_text, target)
            touch_service("translate")
        except Exception as translate_exc:
            fallback = True
            error_message = str(translate_exc)
            console.print(f"[yellow]Text translate failed, fallback to source text: {error_message}")

        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        console.print(
            f"[cyan]Text translate done[/cyan] trace_id={trace_id or '-'} "
            f"target={target} fallback={fallback} in_len={len(source_text)} out_len={len(translated_text or source_text)} ms={elapsed_ms}"
        )

        return jsonify(
            {
                "success": True,
                "trace_id": trace_id or None,
                "source_text": source_text,
                "translated_text": translated_text if translated_text else source_text,
                "target": target,
                "fallback": fallback,
                "error": error_message,
            }
        )
    except Exception as error:
        console.print(f"[red]Text translate error: {error}")
        return jsonify({"success": False, "error": str(error)}), 500
