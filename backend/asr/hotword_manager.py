import re
import threading
from pathlib import Path
from typing import Any

from config import ClientConfig, HotwordConfig


_ZH_TEMPLATE = "# 在此文件放置中文热词，每行一个，开头带井号表示注释，会被省略\n"
_EN_TEMPLATE = "# 在此文件放置英文热词\n# Put English hot words here, one per line. Line starts with # will be ignored.\n"
_RULE_TEMPLATE = (
    "# 在此文件放置自定义规则，每行一条正则表达式，左边是查找模式，右边是替换式，中间用带空格的等号分开\n"
    "毫安时 = mAh\n"
)


def _parse_term_lines(text: str) -> list[str]:
    terms: list[str] = []
    for raw_line in (text or "").splitlines():
        line = raw_line.strip()
        if line and not line.startswith("#"):
            terms.append(line)
    return terms


def _parse_inline_hotwords(text: str) -> list[str]:
    if not isinstance(text, str):
        return []
    return [part.strip() for part in re.split(r"[\n,;，；]+", text) if part.strip()]


class HotwordManager:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._files = {
            "zh": Path(HotwordConfig.hotword_file_zh),
            "en": Path(HotwordConfig.hotword_file_en),
            "rule": Path(HotwordConfig.hotword_file_rule),
        }
        self._templates = {
            "zh": _ZH_TEMPLATE,
            "en": _EN_TEMPLATE,
            "rule": _RULE_TEMPLATE,
        }
        self._mtime_ns: dict[str, int | None] = {key: None for key in self._files}
        self._terms: dict[str, list[str]] = {key: [] for key in self._files}
        self._loaded = False
        self._postprocess_error: str | None = None

    def _load_postprocess_modules(self):
        try:
            from util import hot_sub_en, hot_sub_rule, hot_sub_zh
        except Exception as exc:
            self._postprocess_error = str(exc)
            return None, None, None
        self._postprocess_error = None
        return hot_sub_en, hot_sub_rule, hot_sub_zh

    def refresh_if_needed(self) -> bool:
        with self._lock:
            changed = not self._loaded
            for key, file_path in self._files.items():
                self._ensure_file_exists(file_path, self._templates[key])
                try:
                    current_mtime = file_path.stat().st_mtime_ns
                except FileNotFoundError:
                    current_mtime = None
                if self._mtime_ns[key] != current_mtime:
                    self._reload_file(key, file_path)
                    changed = True
            self._loaded = True
            return changed

    def _ensure_file_exists(self, file_path: Path, template: str) -> None:
        if file_path.exists():
            return
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(template, encoding="utf-8")

    def _reload_file(self, key: str, file_path: Path) -> None:
        content = file_path.read_text(encoding="utf-8")
        self._terms[key] = _parse_term_lines(content)
        hot_sub_en, hot_sub_rule, hot_sub_zh = self._load_postprocess_modules()
        if hot_sub_en is not None and key == "zh":
            hot_sub_zh.多音字 = bool(getattr(ClientConfig, "多音字", True))
            hot_sub_zh.声调 = bool(getattr(ClientConfig, "声调", False))
            hot_sub_zh.风格 = 1 if hot_sub_zh.声调 else 0
            hot_sub_zh.更新热词词典(content)
        elif hot_sub_en is not None and key == "en":
            hot_sub_en.更新热词词典(content)
        elif hot_sub_rule is not None and key == "rule":
            hot_sub_rule.更新热词词典(content)
        try:
            self._mtime_ns[key] = file_path.stat().st_mtime_ns
        except FileNotFoundError:
            self._mtime_ns[key] = None

    def build_model_context(self, inline_hotword: str = "") -> tuple[str, list[str]]:
        self.refresh_if_needed()
        terms: list[str] = []
        if HotwordConfig.context_enabled:
            terms.extend(self._terms["zh"])
            terms.extend(self._terms["en"])
        terms.extend(_parse_inline_hotwords(inline_hotword))

        deduped_terms: list[str] = []
        seen: set[str] = set()
        for term in terms:
            normalized = term.strip()
            key = normalized.casefold()
            if normalized and key not in seen:
                seen.add(key)
                deduped_terms.append(normalized)

        if not HotwordConfig.context_enabled or not deduped_terms:
            return "", deduped_terms

        prefix = "请优先正确识别以下术语、专有名词或品牌名："
        context = prefix
        for term in deduped_terms:
            candidate = f"{context}{term}；"
            if len(candidate) > HotwordConfig.context_max_chars:
                break
            context = candidate
        if context == prefix:
            return "", deduped_terms
        return context, deduped_terms

    def apply_postprocess(self, text: str) -> tuple[str, bool]:
        self.refresh_if_needed()
        original = text or ""
        if not HotwordConfig.postprocess_enabled:
            return original, False
        hot_sub_en, hot_sub_rule, hot_sub_zh = self._load_postprocess_modules()
        if hot_sub_en is None:
            return original, False

        updated = original
        if getattr(ClientConfig, "hot_zh", True):
            updated = hot_sub_zh.热词替换(updated)
        if getattr(ClientConfig, "hot_en", True):
            updated = hot_sub_en.热词替换(updated)
        if getattr(ClientConfig, "hot_rule", True):
            updated = hot_sub_rule.热词替换(updated)
        return updated, updated != original

    def snapshot(self) -> dict[str, Any]:
        self.refresh_if_needed()
        return {
            "zh_terms": len(self._terms["zh"]),
            "en_terms": len(self._terms["en"]),
            "rule_terms": len(self._terms["rule"]),
            "context_enabled": HotwordConfig.context_enabled,
            "postprocess_enabled": HotwordConfig.postprocess_enabled,
            "postprocess_available": self._postprocess_error is None,
            "postprocess_error": self._postprocess_error,
            "context_max_chars": HotwordConfig.context_max_chars,
            "files": {key: str(path) for key, path in self._files.items()},
        }
