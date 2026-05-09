"""Compatibility re-export for backend.shared.text_normalizer."""

from backend.shared.text_normalizer import (
    cleanup_asr_token_text,
    merge_asr_tokens,
    normalize_asr_text,
    normalize_chinese_script,
)

__all__ = [
    "cleanup_asr_token_text",
    "merge_asr_tokens",
    "normalize_asr_text",
    "normalize_chinese_script",
]
