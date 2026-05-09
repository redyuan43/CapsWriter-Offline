import os

from rich.markdown import Markdown

from config import ClientConfig as Config
from util.client_cosmic import console, Cosmic


def _backend_url() -> str:
    backend = getattr(Config, "backend_url", "").strip()
    if backend:
        return backend
    return f"{Config.addr}:{Config.port}"


def _mode_label() -> str:
    mode = getattr(Cosmic, "api_mode", getattr(Config, "api_mode", "optimize")).lower()
    mapping = {
        "transcribe": "ASR only (/api/asr/transcribe)",
        "optimize": "ASR + optimize (/api/asr/transcribe-and-optimize)",
        "translate": "ASR + translate (/api/asr/transcribe-and-translate)",
    }
    return mapping.get(mode, mode)


def _translate_target_label() -> str:
    target = getattr(Cosmic, "translate_target", getattr(Config, "translate_target_default", "zh"))
    return "英文" if str(target).lower().startswith("en") else "中文"


def show_mic_tips():
    console.rule("[bold #d55252]CapsWriter HTTP Client")
    markdown = f"""
项目地址：https://github.com/HaujetZhao/CapsWriter-Offline

这个客户端保留了旧版 CapsWriter 的热键、麦克风和粘贴体验，但所有请求都走当前 HTTP 后端。

使用步骤：

1. 启动 HTTP 后端服务。
2. 运行 Client 端，它会打开系统默认麦克风（Ctrl+C 可重载麦克风）。
3. 按住 `{Config.shortcut}` 键开始录音，松开后上传到后端并自动输出结果。
4. 将音视频文件拖动到 Client 端打开，可以通过同一后端转录生成文本。

说明：

1. 后端地址：`{_backend_url()}`
2. 当前模式：`{_mode_label()}`
3. 模式切换热键：`{Config.mode_hotkey}`
4. 语音命令：`翻译中文` / `翻译英文` / `关闭翻译`
"""
    console.print(Markdown(markdown), highlight=True)
    console.rule()
    console.print(f"\n当前基文件夹：[cyan underline]{os.getcwd()}")
    console.print(f"后端地址：[cyan underline]{_backend_url()}")
    console.print(f"当前所用快捷键：[green4]{Config.shortcut}")
    console.print(f"当前 API 模式：[green4]{_mode_label()}")
    console.print(f"当前翻译目标：[green4]{_translate_target_label()}")
    console.line()


def show_file_tips():
    markdown = f"""
当前模式：{_mode_label()}

将音视频文件拖入这里即可通过 HTTP 后端转录。
生成的 `.txt`、`.merge.txt` 和 `.json` 会写在源文件旁边。
"""
    console.print(Markdown(markdown), highlight=True)
    console.print(f'当前基文件夹：[cyan underline]{os.getcwd()}')
    console.print(f'后端地址： [cyan underline]{_backend_url()}')
