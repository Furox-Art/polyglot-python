"""Regression tests for translator boundaries and CLI locale resolution."""

from __future__ import annotations

import pytest

from polyglot_python import cli
from polyglot_python.translator import (
    LocaleError,
    TokenizeFailure,
    _validate_messages,
    load_locales,
    resolve_locale,
    translate,
)


def test_ellipsis_attribute_is_not_translated() -> None:
    tr = load_locales()["tr"]
    result = translate("x = ....eğer\n", tr)
    assert result.python == "x = ....eğer\n"
    compile(result.python, "<test>", "exec")


def test_compile_deeply_nested_source_fails_cleanly(tmp_path) -> None:  # type: ignore[no-untyped-def]
    source = tmp_path / "deep.py"
    source.write_text("x = " + "-" * 5000 + "1\n", encoding="utf-8")
    assert cli.main(["check", str(source)]) == 1


def test_empty_lang_is_unknown_not_silent_fallback(tmp_path) -> None:  # type: ignore[no-untyped-def]
    program = tmp_path / "prog.tr"
    program.write_text("eğer True:\n    geçiş\n", encoding="utf-8")
    assert cli.main(["check", "--lang", "", str(program)]) == 1


def test_validate_messages_rejects_extra_and_blank() -> None:
    valid = dict(load_locales()["tr"].messages)
    with pytest.raises(LocaleError, match="exactly"):
        _validate_messages("xx", {**valid, "bogus": "x"})
    with pytest.raises(LocaleError, match="missing"):
        _validate_messages("xx", {**valid, "syntax_error": "   "})


def test_keywords_command_accepts_bom_code(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["keywords", "\ufefftr"]) == 0
    assert "Türkçe" in capsys.readouterr().out


def test_locale_less_translate_still_tokenizes() -> None:
    with pytest.raises(TokenizeFailure):
        translate("x = 1\x00\n", None)


@pytest.mark.parametrize("text", [
    "# coding: utf-8\n# polyglot-python: tr\nx = 1\n",
    "#!/usr/bin/env python\n# coding: utf-8\n# polyglot-python: tr\nx = 1\n",
    "# polyglot-python: tr\nx = 1\n",
])
def test_directive_after_coding_cookie(text: str) -> None:
    assert resolve_locale(None, text) == "tr"


def test_directive_after_code_line_still_ignored() -> None:
    assert resolve_locale(None, "x = 1\n# polyglot-python: tr\n") is None
    assert resolve_locale(None, "# coding: utf-8\n# just a comment\nx = 1\n") is None


def test_locale_less_translate_rejects_lone_surrogate() -> None:
    with pytest.raises(TokenizeFailure):
        translate("x = 1\ud834\n", None)


def test_check_directory_uses_each_files_own_locale(tmp_path) -> None:  # type: ignore[no-untyped-def]
    turkish = tmp_path / "a.tr"
    turkish.write_text("eğer True:\n    geçiş\n", encoding="utf-8")
    spanish = tmp_path / "b.es"
    spanish.write_text("si True:\n    pasar\n", encoding="utf-8")
    assert cli.main(["check", "--lang", "tr", str(tmp_path)]) == 0
    # Explicit --lang still wins for a directly named file.
    assert cli.main(["check", "--lang", "tr", str(spanish)]) == 1
