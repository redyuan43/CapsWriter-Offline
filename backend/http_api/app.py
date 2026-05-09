from pathlib import Path
import os
import sys

from flask import Flask
from flask_cors import CORS

from backend.http_api.routes.asr import bp as asr_bp
from backend.http_api.routes.services import bp as services_bp
from backend.http_api.routes.status import bp as status_bp
from backend.http_api.routes.translate import bp as translate_bp
from backend.http_api.routes.tts import bp as tts_bp
from backend.services.runtime import get_service_registry
from backend.shared.config import ASRConfig, TranslateConfig
from backend.shared.console import console
from backend.shared.model_checks import check_model


BASE_DIR = Path(__file__).resolve().parents[2]
os.environ["OLLAMA_MODELS"] = str(BASE_DIR / "models" / "ollama")
os.environ["FLASH_ATTENTION_FORCE_BUILD"] = "FALSE"
os.environ["TRANSFORMERS_NO_ADVISORY_WARNINGS"] = "1"
os.environ["TRANSFORMERS_ATTN_IMPLEMENTATION"] = "eager"
os.chdir(str(BASE_DIR))
HTTP_API_PORT = int(os.getenv("HTTP_API_PORT", "8001"))


def create_app():
    app = Flask(__name__)
    CORS(app)
    app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024
    app.register_blueprint(status_bp)
    app.register_blueprint(services_bp)
    app.register_blueprint(translate_bp)
    app.register_blueprint(tts_bp)
    app.register_blueprint(asr_bp)
    return app


def main():
    try:
        import flask  # noqa: F401
        import flask_cors  # noqa: F401
    except ImportError:
        console.print("[red]Flask is not installed. Please install it with:")
        console.print("[yellow]  pip install flask flask-cors")
        sys.exit(1)

    check_model()
    console.line(2)
    console.rule("[bold #d55252]CapsWriter HTTP API Server (Qwen3-ASR)")
    console.line()
    console.print("项目地址：[cyan underline]https://github.com/HaujetZhao/CapsWriter-Offline", end="\n\n")
    console.print(f"当前基文件夹：[cyan underline]{BASE_DIR}", end="\n\n")
    get_service_registry()
    console.print(f"[cyan]ASR lazy-load enabled (idle timeout: {getattr(ASRConfig, 'idle_timeout_sec', 0)}s)")
    console.print(f"[cyan]Translate manager enabled (idle timeout: {getattr(TranslateConfig, 'idle_timeout_sec', 0)}s)")
    console.rule("[green3]HTTP API 服务已就绪")
    console.line()
    app = create_app()
    console.print(f"[green]HTTP API Server starting on http://0.0.0.0:{HTTP_API_PORT}")
    app.run(host="0.0.0.0", port=HTTP_API_PORT, threaded=True)


__all__ = ["create_app", "main"]
