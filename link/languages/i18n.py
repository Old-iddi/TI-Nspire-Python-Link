"""Internationalization: load UI strings from language-specific Python modules."""
import importlib
from typing import Optional

DEFAULT_LANGUAGE = 'en'
SUPPORTED_LANGUAGES = ('en', 'it')

_lang: str = DEFAULT_LANGUAGE
_strings = None


def init(lang: Optional[str] = None) -> None:
    set_language(lang or DEFAULT_LANGUAGE)


def set_language(lang: str) -> None:
    global _lang, _strings
    if lang not in SUPPORTED_LANGUAGES:
        lang = DEFAULT_LANGUAGE
    _lang = lang
    _strings = importlib.import_module(f'link.languages.strings_{lang}')


def get_language() -> str:
    return _lang


def strings():
    """Return the module containing strings for the active language."""
    if _strings is None:
        init()
    return _strings


def tr(key: str, **kwargs) -> str:
    value = getattr(strings(), key)
    return value.format(**kwargs) if kwargs else value


init()
