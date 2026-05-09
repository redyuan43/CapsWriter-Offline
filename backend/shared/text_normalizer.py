import re
from functools import lru_cache

from backend.shared.config import ServerConfig as Config
from backend.shared.chinese_itn import chinese_to_num
from backend.shared.format_tools import adjust_space


_SPACED_LATIN_RE = re.compile(r'(?<![A-Za-z0-9])(?:[A-Za-z0-9]\s+){1,}[A-Za-z0-9](?![A-Za-z0-9])')
_NON_LATIN_SPACE_RE = re.compile(r'([^A-Za-z0-9]) (?![A-Za-z0-9])')
_SPACE_BEFORE_PUNC_RE = re.compile(r'\s+([，。！？；：、,.!?;:])')
_MULTI_SPACE_RE = re.compile(r'[ \t]{2,}')
_CJK_LATIN_SPACE_RE = re.compile(r'([\u4e00-\u9fff])\s+([A-Za-z0-9])|([A-Za-z0-9])\s+([\u4e00-\u9fff])')


def _collapse_spaced_latin(text: str) -> str:
    return _SPACED_LATIN_RE.sub(lambda match: re.sub(r'\s+', '', match.group(0)), text)


def _normalize_cjk_latin_spacing_mode(mode: str) -> str:
    value = str(mode or '').strip().lower()
    if value in {'spaced', 'space', 'readable'}:
        return 'spaced'
    return 'compact'


def _collapse_cjk_latin_spacing(text: str, spacing_mode: str = '') -> str:
    if _normalize_cjk_latin_spacing_mode(
        spacing_mode or getattr(Config, 'cjk_latin_spacing', 'compact')
    ) == 'spaced':
        return text
    return _CJK_LATIN_SPACE_RE.sub(lambda match: ''.join(part for part in match.groups() if part), text)


def cleanup_asr_token_text(text: str, spacing_mode: str = '') -> str:
    normalized = str(text or '')
    normalized = normalized.replace('@@ ', '')
    normalized = _collapse_spaced_latin(normalized)
    normalized = _collapse_cjk_latin_spacing(normalized, spacing_mode)
    normalized = _NON_LATIN_SPACE_RE.sub(r'\1', normalized)
    normalized = _SPACE_BEFORE_PUNC_RE.sub(r'\1', normalized)
    normalized = _MULTI_SPACE_RE.sub(' ', normalized)
    return normalized.strip()


def merge_asr_tokens(tokens, fallback_text: str = '') -> str:
    if tokens:
        raw_text = ' '.join(str(token) for token in tokens if token)
        return cleanup_asr_token_text(raw_text)
    return cleanup_asr_token_text(fallback_text)


def _normalize_output_script(target_script: str) -> str:
    value = str(target_script or '').strip().lower()
    if value in {'preserve', 'keep', 'auto', 'none', '原样', '原樣'}:
        return 'preserve'
    if value in {'traditional', 'trad', 'zh-hant', 'hant', '繁体', '繁體'}:
        return 'traditional'
    return 'simplified'


@lru_cache(maxsize=3)
def _get_opencc_converter(target_script: str):
    normalized_target = _normalize_output_script(target_script)
    if normalized_target == 'preserve':
        return None

    try:
        from opencc import OpenCC
    except ImportError:
        return False

    return OpenCC('t2s' if normalized_target == 'simplified' else 's2t')


def normalize_chinese_script(text: str, target_script: str = '') -> str:
    converter = _get_opencc_converter(target_script or getattr(Config, 'output_chinese_script', 'simplified'))
    if converter in (None, False):
        return text
    return converter.convert(text)


def normalize_asr_text(text: str) -> str:
    normalized = cleanup_asr_token_text(text)
    spacing_mode = getattr(Config, 'cjk_latin_spacing', 'compact')

    if getattr(Config, 'format_num', True):
        normalized = chinese_to_num(normalized)

    if getattr(Config, 'format_spell', True):
        normalized = adjust_space(normalized)
        normalized = cleanup_asr_token_text(normalized, spacing_mode)

    normalized = normalize_chinese_script(normalized)
    return cleanup_asr_token_text(normalized, spacing_mode)
