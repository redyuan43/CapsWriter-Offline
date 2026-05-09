import os
import sys
from pathlib import Path


from backend.shared.config import ASRConfig, TTSConfig
from backend.shared.console import console


def _uses_remote_tts_service() -> bool:
    service_url = (os.getenv("TTS_SERVICE_URL", "") or "").strip().lower()
    if not service_url:
        return False
    return not (
        service_url.startswith("http://127.0.0.1:")
        or service_url.startswith("https://127.0.0.1:")
        or service_url.startswith("http://localhost:")
        or service_url.startswith("https://localhost:")
    )


def check_model():
    qwen_path = Path(ASRConfig.qwen_model)
    if not qwen_path.exists():
        console.print(f'''
    未能找到模型文件 

    未找到：{qwen_path}

    本服务端需要 Qwen3-ASR-1.7B 模型，
    请下载模型并放置到： {Path() / 'models'} 
    同时请确保 NVIDIA GPU 与 CUDA 环境可用（本版本不支持 CPU 推理）

        ''', style='bright_red')
        if sys.stdin.isatty():
            input('按回车退出')
        sys.exit()

    if not getattr(TTSConfig, 'enabled', True):
        console.print('[yellow]已禁用 TTS，跳过 TTS 模型目录检查')
        return

    if _uses_remote_tts_service():
        console.print('[yellow]检测到远程 TTS_SERVICE_URL，跳过本地 TTS 模型目录检查')
        return

    tts_path = Path(TTSConfig.local_model_dir)
    if not tts_path.exists():
        console.print(f'''
    未能找到 TTS 模型文件

    未找到：{tts_path}

    语音播报模式需要 Qwen3-TTS 模型，请先执行：
      python ops/tools/download_qwen3_tts_model.py

    并确认模型目录在：{Path() / 'models'}

        ''', style='bright_red')
        if sys.stdin.isatty():
            input('按回车退出')
        sys.exit()
