import json
import time
import urllib.error
import urllib.request
from typing import Optional

from config import TranslateConfig

from backend.shared.console import console


CHINESE_CLEANUP_MODEL = "qwen2.5:0.5b"


def normalize_translate_target(target: Optional[str]) -> str:
    value = (target or TranslateConfig.default_target or "zh").strip().lower()
    zh_aliases = {"zh", "zh-cn", "zh-hans", "cn", "chinese", "中文", "汉语"}
    en_aliases = {"en", "en-us", "english", "英文"}
    if value in en_aliases:
        return "en"
    if value in zh_aliases:
        return "zh"
    return "zh"


def build_translate_messages(source_text: str, target: str) -> list:
    if target == "en":
        prompt = (
            "Translate the following text into natural English.\n"
            "Return translation only. No explanation.\n\n"
            f"Text:\n{source_text}"
        )
    else:
        prompt = (
            "请将下面文本翻译成简体中文。\n"
            "只输出译文，不要解释。\n\n"
            f"原文：\n{source_text}"
        )
    return [
        {"role": "system", "content": "You are a machine translation engine. Return only translated text."},
        {"role": "user", "content": prompt},
    ]


def build_cleanup_messages(source_text: str) -> list:
    prompt = (
        "请对下面这段中文语音识别结果做保守清理。\n"
        "只删除这些内容：填充词、无意义重复、明显自我修正里被否定的前一半。\n"
        "不要改成书面语，不要润色，不要重组句子，不要替换正常用词，不要补充内容。\n"
        "如果原文基本无需处理，就原样返回。\n"
        "只输出清理后的文本，不要解释。\n\n"
        f"原文：\n{source_text}"
    )
    return [
        {"role": "system", "content": "你是一个中文语音转写后处理引擎，只做轻度口误清理，只返回处理后的文本。"},
        {"role": "user", "content": prompt},
    ]


def is_chinese_dominant_text(text: str) -> bool:
    source = text or ""
    non_space_chars = [char for char in source if not char.isspace()]
    if not non_space_chars:
        return False

    cjk_count = sum(1 for char in non_space_chars if "\u4e00" <= char <= "\u9fff")
    return cjk_count >= 4 and (cjk_count / len(non_space_chars)) >= 0.4


def clean_translation_text(text: str) -> str:
    cleaned = (text or "").strip()
    if cleaned.startswith("```") and cleaned.endswith("```"):
        lines = cleaned.splitlines()
        if len(lines) >= 3:
            cleaned = "\n".join(lines[1:-1]).strip()
    return cleaned


def _chat_with_ollama(messages: list, *, model: str, temperature: float = 0) -> str:
    if not getattr(TranslateConfig, "enabled", True):
        raise RuntimeError("Translation is disabled in config")

    payload = {
        "model": model,
        "stream": False,
        "options": {"temperature": temperature},
        "messages": messages,
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    url = TranslateConfig.ollama_base_url.rstrip("/") + "/api/chat"
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})

    timeout = float(getattr(TranslateConfig, "ollama_timeout", 30))
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))

    message = ((payload or {}).get("message") or {}).get("content", "")
    cleaned = clean_translation_text(message)
    if not cleaned:
        raise RuntimeError("Empty translation response from Ollama")
    return cleaned


def translate_text_with_ollama(source_text: str, target: str) -> str:
    text = (source_text or "").strip()
    if not text:
        return ""

    normalized_target = normalize_translate_target(target)
    return _chat_with_ollama(
        build_translate_messages(text, normalized_target),
        model=TranslateConfig.ollama_model,
        temperature=0,
    )


def cleanup_chinese_asr_text_with_ollama(source_text: str) -> str:
    text = (source_text or "").strip()
    if not text:
        return ""

    return _chat_with_ollama(
        build_cleanup_messages(text),
        model=CHINESE_CLEANUP_MODEL,
        temperature=0,
    )


def process_asr_text_for_translate_mode(source_text: str, target: str) -> dict:
    text = (source_text or "").strip()
    normalized_target = normalize_translate_target(target)
    response = {
        "text": text,
        "translated_text": text,
        "translate_target": normalized_target,
        "postprocess_mode": "none",
        "translation_success": True,
        "translation_error": None,
        "enhanced_by_ai": False,
    }

    if not text:
        return response

    if normalized_target == "zh" and is_chinese_dominant_text(text):
        response["postprocess_mode"] = "cleanup"
        try:
            cleaned_text = cleanup_chinese_asr_text_with_ollama(text)
            if cleaned_text:
                response["text"] = cleaned_text
                response["translated_text"] = cleaned_text
                response["enhanced_by_ai"] = True
            else:
                response["translation_success"] = False
                response["translation_error"] = "Empty cleanup response from Ollama"
        except Exception as error:
            response["translation_success"] = False
            response["translation_error"] = str(error)
        return response

    response["postprocess_mode"] = "translate"
    try:
        translated_text = translate_text_with_ollama(text, normalized_target)
        response["text"] = translated_text
        response["translated_text"] = translated_text
        response["enhanced_by_ai"] = True
    except Exception as error:
        response["translation_success"] = False
        response["translation_error"] = str(error)
    return response


def warm_translate_service_sync() -> dict:
    if not getattr(TranslateConfig, "enabled", True):
        return {"warmed": False, "disabled": True}
    if not getattr(TranslateConfig, "warm_on_load", False):
        return {"warmed": False, "skipped": True}

    t0 = time.perf_counter()
    try:
        translate_text_with_ollama("你好", normalize_translate_target(TranslateConfig.default_target))
    except Exception as error:
        console.print(f"[yellow]Translate warmup failed: {error}")
        return {"warmed": False, "error": str(error)}

    return {"warmed": True, "elapsed_ms": int((time.perf_counter() - t0) * 1000)}


def release_translate_service_sync() -> dict:
    keep_alive = (getattr(TranslateConfig, "ollama_keep_alive", "") or "").strip()
    if not keep_alive:
        return {"released": False, "skipped": True}

    payload = {"model": TranslateConfig.ollama_model, "keep_alive": 0}
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    url = TranslateConfig.ollama_base_url.rstrip("/") + "/api/generate"
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})

    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            response.read()
    except urllib.error.HTTPError as error:
        return {"released": False, "error": f"HTTP {error.code}"}
    except Exception as error:
        return {"released": False, "error": str(error)}
    return {"released": True}
