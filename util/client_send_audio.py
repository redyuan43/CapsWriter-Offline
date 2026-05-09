import asyncio
import io
import re
import time
import uuid
import wave
from pathlib import Path
from typing import List, Optional

import numpy as np

from config import ClientConfig as Config
from util.client_backend_http import post_audio, post_audio_stream, post_optimize
from util.client_cosmic import Cosmic, console
from util.client_create_file import create_file
from util.client_finish_file import finish_file
from util.client_hot_sub import hot_sub
from util.client_rename_audio import rename_audio
from util.client_strip_punc import strip_punc
from util.client_type_result import type_result
from util.client_write_file import write_file
from util.client_write_md import write_md
from util.status_overlay import overlay


def _build_wav_bytes(chunks: List[np.ndarray]) -> bytes:
    if not chunks:
        return b""
    audio = np.concatenate(chunks, axis=0)
    if audio.ndim == 2:
        audio = audio.mean(axis=1)
    if audio.size == 0:
        return b""

    downsampled = audio[::3]
    clipped = np.clip(downsampled, -1.0, 1.0)
    pcm = (clipped * 32767).astype("<i2")

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wave_file:
        wave_file.setnchannels(1)
        wave_file.setsampwidth(2)
        wave_file.setframerate(16000)
        wave_file.writeframes(pcm.tobytes())
    buffer.seek(0)
    return buffer.read()


def _extract_text(result: dict) -> str:
    candidates = [
        result.get("processed_text"),
        result.get("text"),
        result.get("transcript"),
        result.get("result"),
    ]
    for item in candidates:
        if isinstance(item, str) and item.strip():
            return item
        if isinstance(item, dict):
            value = item.get("text") or item.get("processed_text")
            if isinstance(value, str) and value.strip():
                return value
    return ""


def _search_text(obj: Optional[object]) -> str:
    if isinstance(obj, str):
        return obj.strip()
    if isinstance(obj, dict):
        for key in ("processed_text", "text", "transcript", "content"):
            value = obj.get(key)
            if isinstance(value, str) and value.strip():
                return value
        for value in obj.values():
            text = _search_text(value)
            if text:
                return text
    if isinstance(obj, (list, tuple)):
        for item in obj:
            text = _search_text(item)
            if text:
                return text
    return ""


def _normalize_translate_target(target: str = "") -> str:
    value = (target or getattr(Config, "translate_target_default", "zh")).strip().lower()
    if value in {"en", "en-us", "english", "英文"}:
        return "en"
    return "zh"


def _normalize_command_text(text: str) -> str:
    if not isinstance(text, str):
        return ""
    normalized = text.strip().lower()
    normalized = re.sub(r"\s+", "", normalized)
    normalized = re.sub(r"[，。！？、,.!?;；:：\"'“”‘’`~\\-_=+()\\[\\]{}<>《》【】/\\\\|]", "", normalized)

    prefixes = ("请", "麻烦", "帮我", "给我", "请你", "请帮我", "切换到", "切到")
    suffixes = ("一下", "一下吧", "吧", "呀", "啊", "呢", "模式", "模式吧", "模式呀", "模式啊")
    changed = True
    while changed and normalized:
        changed = False
        for prefix in prefixes:
            if normalized.startswith(prefix):
                normalized = normalized[len(prefix):]
                changed = True
        for suffix in suffixes:
            if normalized.endswith(suffix):
                normalized = normalized[:-len(suffix)]
                changed = True
    return normalized


def _command_values(config_key: str, defaults: List[str]) -> List[str]:
    values = getattr(Config, config_key, defaults)
    if isinstance(values, str):
        values = [values]
    if not isinstance(values, (list, tuple, set)):
        return defaults
    normalized_values = [str(v).strip() for v in values if isinstance(v, str) and str(v).strip()]
    return normalized_values or defaults


def _match_voice_command(source_text: str, phrases: List[str]) -> bool:
    text = _normalize_command_text(source_text)
    if not text:
        return False
    for phrase in phrases:
        target = _normalize_command_text(phrase)
        if not target:
            continue
        if text == target:
            return True
        if text.startswith(target) and len(text) - len(target) <= 2:
            return True
    return False


def _handle_mode_switch_command(asr_text: str) -> bool:
    zh_commands = _command_values("voice_cmd_translate_zh", ["翻译中文", "翻译到中文", "翻译成中文"])
    en_commands = _command_values("voice_cmd_translate_en", ["翻译英文", "翻译到英文", "翻译成英文"])
    off_commands = _command_values("voice_cmd_translate_off", ["关闭翻译", "取消翻译", "退出翻译", "停止翻译"])

    if _match_voice_command(asr_text, off_commands):
        Cosmic.api_mode = "transcribe"
        overlay.update_transcript("")
        overlay.flash_message("已退出翻译模式", duration_ms=1800, animate=False)
        overlay.show_status("仅语音识别模式", animate=False, color="#22c55e")
        overlay.hide(delay_ms=700)
        console.print("[cyan]语音命令：已退出翻译模式（仅语音识别）[/]")
        return True

    if _match_voice_command(asr_text, zh_commands):
        Cosmic.api_mode = "translate"
        Cosmic.translate_target = "zh"
        overlay.update_transcript("")
        overlay.flash_message("翻译模式：中文", duration_ms=1800, animate=False)
        overlay.show_status("翻译模式：中文", animate=False, color="#22c55e")
        overlay.hide(delay_ms=700)
        console.print("[cyan]语音命令：已切换翻译模式（目标语言：中文）[/]")
        return True

    if _match_voice_command(asr_text, en_commands):
        Cosmic.api_mode = "translate"
        Cosmic.translate_target = "en"
        overlay.update_transcript("")
        overlay.flash_message("翻译模式：英文", duration_ms=1800, animate=False)
        overlay.show_status("翻译模式：英文", animate=False, color="#22c55e")
        overlay.hide(delay_ms=700)
        console.print("[cyan]语音命令：已切换翻译模式（目标语言：英文）[/]")
        return True

    return False


def _show_translation_fallback_warning(error: str = "") -> None:
    message = "翻译失败，已回退原文"
    overlay.append_message(message)
    if error:
        console.print(f"[yellow]{message}: {error}[/]")
    else:
        console.print(f"[yellow]{message}[/]")


def _consume_stream_response(mode: str, audio_bytes: bytes, filename: str, translate_target: str = "") -> dict:
    result = {
        "asr_text": "",
        "optimized_text": "",
        "translated_text": "",
        "final_text": "",
        "translation_success": None,
        "translation_error": None,
        "translate_target": _normalize_translate_target(translate_target),
        "error": None,
    }

    def _push(message: str) -> None:
        if message:
            overlay.append_message(message)

    def _extract_stage_text(event: dict, *keys: str) -> str:
        for key in keys:
            value = event.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        return ""

    for event in post_audio_stream(mode, audio_bytes, filename, translate_target):
        stage = (event.get("stage") or "").lower()
        if stage == "start":
            overlay.show_status("处理中...", animate=True, color="#22c55e", style="bars")
            _push(event.get("message", "正在处理..."))
        elif stage == "asr_complete":
            text = _extract_stage_text(event, "text", "asr_text", "recognized_text")
            result["asr_text"] = text
            overlay.show_status("识别中...", animate=True, color="#22c55e", style="bars")
            if text:
                _push(f"识别: {text}")
        elif stage == "optimizing":
            overlay.show_status("正在优化...", animate=True, color="#22c55e", style="bars")
            _push(event.get("message", "正在优化..."))
        elif stage == "optimize_complete":
            text = _extract_stage_text(event, "text", "optimized_text")
            if text:
                result["optimized_text"] = text
            overlay.show_status("优化完成", animate=False, color="#22c55e")
            if result["optimized_text"]:
                _push(f"优化: {result['optimized_text']}")
        elif stage == "translating":
            overlay.show_status("正在翻译...", animate=True, color="#22c55e", style="bars")
            _push(event.get("message", "正在翻译..."))
        elif stage == "translate_complete":
            text = _extract_stage_text(event, "translated_text", "text", "final_text")
            if text:
                result["translated_text"] = text
            if event.get("translate_target"):
                result["translate_target"] = _normalize_translate_target(str(event.get("translate_target")))
            success = event.get("success")
            if success is False:
                result["translation_success"] = False
                result["translation_error"] = event.get("error") or event.get("message")
                overlay.show_status("翻译失败，回退原文", animate=False, color="#f97316")
            else:
                result["translation_success"] = True
                overlay.show_status("翻译完成", animate=False, color="#22c55e")
            if result["translated_text"]:
                _push(f"翻译: {result['translated_text']}")
        elif stage == "done":
            final_text = _extract_stage_text(event, "final_text", "translated_text", "optimized_text", "asr_text", "text") or result["optimized_text"] or result["asr_text"] or ""
            result["final_text"] = final_text
            translated_text = _extract_stage_text(event, "translated_text")
            if translated_text:
                result["translated_text"] = translated_text
            if event.get("translate_target"):
                result["translate_target"] = _normalize_translate_target(str(event.get("translate_target")))
            if event.get("translation_success") is not None:
                result["translation_success"] = bool(event.get("translation_success"))
            if event.get("translation_error"):
                result["translation_error"] = str(event.get("translation_error"))
            overlay.show_status("识别完成", animate=False, color="#22c55e")
            if final_text:
                _push(f"结果: {final_text}")
            break
        elif stage == "error":
            message = event.get("error") or event.get("message") or "流式接口错误"
            overlay.show_status("处理失败", animate=False, color="#ef4444")
            _push(message)
            result["error"] = message
            break
    return result


async def send_audio():
    task_id = str(uuid.uuid4())
    time_start = 0.0
    cache: List[np.ndarray] = []
    recorded: List[np.ndarray] = []
    duration = 0.0
    file_path: Optional[Path] = None
    file_handle = None

    try:
        while task := await Cosmic.queue_in.get():
            Cosmic.queue_in.task_done()

            if task["type"] == "begin":
                time_start = task["time"]
                continue

            if task["type"] == "data":
                chunk = task["data"]
                if task["time"] - time_start < Config.threshold:
                    cache.append(chunk)
                    continue

                if Config.save_audio and not file_path:
                    file_path, file_handle = create_file(chunk.shape[1], time_start)
                    Cosmic.audio_files[task_id] = str(file_path)

                data = np.concatenate(cache, axis=0) if cache else chunk
                cache.clear()
                recorded.append(data.copy())
                duration += len(data) / 48000

                if Config.save_audio and file_handle is not None:
                    write_file(file_handle, data)

            elif task["type"] == "finish":
                if cache:
                    data = np.concatenate(cache, axis=0)
                    recorded.append(data)
                    duration += len(data) / 48000
                    cache.clear()

                if Config.save_audio and file_handle is not None:
                    finish_file(file_handle)

                console.print(f"任务标识：{task_id}")
                console.print(f"    录音时长：{duration:.2f}s")

                wav_bytes = _build_wav_bytes(recorded)
                if not wav_bytes:
                    console.print("    Audio too short, skipped.")
                    overlay.show_status("录音过短", animate=False, color="#f97316")
                    overlay.update_transcript("")
                    overlay.hide(delay_ms=500)
                    break

                filename = Path(file_path).name if file_path else "mic.wav"
                mode = getattr(Cosmic, "api_mode", getattr(Config, "api_mode", "optimize")).lower()
                translate_target = _normalize_translate_target(getattr(Cosmic, "translate_target", ""))
                stream_result = None
                if getattr(Config, "use_stream_api", True):
                    try:
                        stream_result = await asyncio.to_thread(_consume_stream_response, mode, wav_bytes, filename, translate_target)
                    except Exception as exc:
                        stream_result = {"exception": exc}

                if stream_result and not stream_result.get("error") and not stream_result.get("exception"):
                    asr_text = stream_result.get("asr_text") or stream_result.get("final_text") or stream_result.get("translated_text") or ""
                    if _handle_mode_switch_command(asr_text):
                        break

                    if mode == "translate" and (stream_result.get("translation_success") is False or stream_result.get("translation_error")):
                        _show_translation_fallback_warning(str(stream_result.get("translation_error") or ""))

                    raw_text = stream_result.get("final_text") or stream_result.get("translated_text") or stream_result.get("optimized_text") or stream_result.get("asr_text")
                    if raw_text:
                        text = strip_punc(hot_sub(raw_text))
                        await type_result(text)
                        overlay.update_transcript(text)
                        overlay.show_status("识别完成", animate=False, color="#22c55e")
                        overlay.hide(delay_ms=500)

                        new_path = rename_audio(task_id, text, time_start) if Config.save_audio and file_path else None
                        if Config.save_audio:
                            write_md(text, time_start, new_path)

                        console.print(f"    识别结果：[green]{text}[/]")
                        console.line()
                        break

                if stream_result:
                    if stream_result.get("error"):
                        console.print(f"[red]流式接口错误：{stream_result['error']}[/]")
                    if stream_result.get("exception"):
                        console.print(f"[yellow]流式接口异常：{stream_result['exception']}[/]")

                overlay.show_status("处理中...", animate=True, color="#22c55e", style="bars")
                try:
                    response = await asyncio.to_thread(post_audio, mode, wav_bytes, filename, translate_target)
                except Exception as exc:
                    console.print(f"[red]发送到后端失败：{exc}[/]")
                    overlay.show_status("发送失败", animate=False, color="#ef4444")
                    overlay.update_transcript("")
                    overlay.hide(delay_ms=500)
                    break

                asr_text = response.get("asr_text") or response.get("recognized_text") or response.get("text") or _search_text(response)
                if _handle_mode_switch_command(asr_text):
                    break

                if mode == "translate" and (response.get("translation_success") is False or response.get("translation_error")):
                    _show_translation_fallback_warning(str(response.get("translation_error") or ""))

                preferred_keys = {
                    "transcribe": ["recognized_text", "text", "optimized_text"],
                    "optimize": ["optimized_text", "recognized_text", "text"],
                    "translate": ["translated_text", "translation", "recognized_text", "optimized_text", "text"],
                }
                text = None
                for key in preferred_keys.get(mode, []):
                    value = response.get(key)
                    if isinstance(value, str) and value.strip():
                        text = value
                        break

                if not text and isinstance(response.get("asr_result"), dict):
                    asr_result = response["asr_result"]
                    text = asr_result.get("text") or asr_result.get("raw_text")

                if not text and mode == "transcribe":
                    try:
                        optimize_mode = getattr(Config, "auto_optimize_mode", "optimize")
                        source_text = response.get("recognized_text") or response.get("text") or _search_text(response)
                        opt_resp = await asyncio.to_thread(post_optimize, source_text or "", optimize_mode)
                        text = _extract_text(opt_resp) or _search_text(opt_resp)
                    except Exception as exc:
                        console.print(f"[yellow]文本优化失败：{exc}[/]")

                if not text:
                    text = _search_text(response)

                skip_markers = {"", "none", "no change", "无修改", "未修改", "暂无内容"}
                candidate = (text or "").strip()
                if not candidate or candidate.lower() in skip_markers:
                    console.print("[red]后端未返回识别文本[/]")
                    overlay.show_status("未得到识别结果", animate=False, color="#f97316")
                    overlay.update_transcript("")
                    overlay.hide(delay_ms=500)
                    break

                text = strip_punc(hot_sub(candidate))
                await type_result(text)
                overlay.update_transcript(text)
                overlay.show_status("识别完成", animate=False, color="#22c55e")
                overlay.hide(delay_ms=500)

                new_path = rename_audio(task_id, text, time_start) if Config.save_audio and file_path else None
                if Config.save_audio:
                    write_md(text, time_start, new_path)

                console.print(f"    识别结果：[green]{text}[/]")
                console.line()
                break
    except Exception as exc:
        console.print(f"[red]处理录音时发生错误：{exc}[/]")
        overlay.show_status("处理失败", animate=False, color="#ef4444")
        overlay.update_transcript("")
        overlay.hide(delay_ms=500)
