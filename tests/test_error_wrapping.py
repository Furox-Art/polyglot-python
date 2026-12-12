"""Malformed locale data always surfaces as LocaleError; base error exported."""

from __future__ import annotations

import pytest

import polyglot_python
from polyglot_python.translator import Locale, LocaleError, _parse_locales


def test_parse_locales_invalid_json_is_locale_error() -> None:
    with pytest.raises(LocaleError, match="invalid JSON"):
        _parse_locales("{not json")


def test_locale_none_keywords_is_locale_error() -> None:
    with pytest.raises(LocaleError, match="must be mappings"):
        Locale(code="xx", name="Test", keywords=None, messages={})  # type: ignore[arg-type]


def test_locale_string_messages_is_locale_error() -> None:
    with pytest.raises(LocaleError, match="must be mappings"):
        Locale(code="xx", name="Test", keywords={}, messages="abc")  # type: ignore[arg-type]


def test_polyglot_error_exported_from_root() -> None:
    assert issubclass(polyglot_python.LocaleError, polyglot_python.PolyglotError)
    assert issubclass(polyglot_python.TokenizeFailure, polyglot_python.PolyglotError)
    assert "PolyglotError" in polyglot_python.__all__
