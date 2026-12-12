"""polyglot-python: deterministic multilingual Python keyword transpiler."""

from .translator import (
    Locale,
    LocaleError,
    PolyglotError,
    TokenizeFailure,
    Translation,
    has_locale_suffix,
    load_locales,
    resolve_locale,
    translate,
)

__version__ = "0.2.3"

__all__ = [
    "Locale",
    "LocaleError",
    "PolyglotError",
    "TokenizeFailure",
    "Translation",
    "__version__",
    "has_locale_suffix",
    "load_locales",
    "resolve_locale",
    "translate",
]
