from flask import Blueprint, jsonify, request

from backend.asr.remote_proxy import asr_remote_enabled, build_remote_asr_service_snapshot
from backend.services.runtime import ensure_service_ready, get_services_status, unload_service
from backend.shared.console import console


bp = Blueprint("services", __name__)


def _get_effective_services_status():
    services = get_services_status()
    if asr_remote_enabled():
        services = dict(services)
        services["asr"] = build_remote_asr_service_snapshot()
    return services


@bp.route("/api/services/status", methods=["GET"])
def services_status():
    return jsonify({"success": True, "services": _get_effective_services_status()})


@bp.route("/api/services/<service>/load", methods=["POST"])
def load_service(service):
    if service == "asr" and asr_remote_enabled():
        return jsonify(
            {
                "success": True,
                "service": service,
                "result": {"success": True, "status": "ready", "remote": True, "already_loaded": True},
                "services": _get_effective_services_status(),
            }
        )
    try:
        return jsonify(
            {
                "success": True,
                "service": service,
                "result": ensure_service_ready(service),
                "services": _get_effective_services_status(),
            }
        )
    except KeyError:
        return jsonify({"success": False, "error": f"Unknown service: {service}"}), 404
    except Exception as error:
        console.print(f"[red]Service load error ({service}): {error}")
        return jsonify({"success": False, "error": str(error)}), 500


@bp.route("/api/services/<service>/unload", methods=["POST"])
def unload_service_route(service):
    if service == "asr" and asr_remote_enabled():
        return jsonify(
            {
                "success": True,
                "service": service,
                "result": {"success": True, "status": "ready", "remote": True, "ignored": True},
                "services": _get_effective_services_status(),
            }
        )
    try:
        data = request.get_json(silent=True) or {}
        result = unload_service(service, reason=str(data.get("reason") or "manual"), force=bool(data.get("force", False)))
        return jsonify(
            {
                "success": True,
                "service": service,
                "result": result,
                "services": _get_effective_services_status(),
            }
        )
    except KeyError:
        return jsonify({"success": False, "error": f"Unknown service: {service}"}), 404
    except Exception as error:
        console.print(f"[red]Service unload error ({service}): {error}")
        return jsonify({"success": False, "error": str(error)}), 500
