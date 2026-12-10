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
    # Depth beyond every supported CPython parser stack (the exact
    # threshold varies by build; 5000 compiles fine on some).
    source.write_text("x = " + "-" * 100000 + "1\n", encoding="utf-8")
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


# --- Final hunt (2026-12-10): empty sources, Unicode normalization,
# --- spawn/output safety, locale validation.

def test_empty_and_bom_only_sources_do_not_crash() -> None:
    assert resolve_locale(None, "", "x.tr") == "tr"
    assert resolve_locale(None, "\ufeff", "x.tr") == "tr"
    assert resolve_locale(None, "", "x.unknown") is None


def test_cli_empty_file_checks_clean(tmp_path) -> None:  # type: ignore[no-untyped-def]
    empty = tmp_path / "empty.tr"
    empty.write_text("", encoding="utf-8")
    assert cli.main(["check", str(empty)]) == 0


def test_nfd_localized_keywords_translate() -> None:
    import unicodedata

    tr = load_locales()["tr"]
    src = unicodedata.normalize("NFD", "eğer Doğru:\n    geç\n")
    out = translate(src, tr)
    assert out.python == "if True:\n    pass\n"
    compile(out.python, "<test>", "exec")


def test_eol_syntax_error_column_maps_to_original_end() -> None:
    tr = load_locales()["tr"]
    out = translate("eğer Doğru:\n    geç\n", tr)
    # Translated "if True" occupies columns 1..7 (0-based span of Doğru is
    # 5..10 in the original); the end-of-line offset maps near the token end.
    mapped = out.original_column(1, 8)
    assert mapped >= 8


def test_surrogate_tokenize_position_is_located() -> None:
    tr = load_locales()["tr"]
    with pytest.raises(TokenizeFailure) as excinfo:
        translate("x=1\ny=\ud834\n", tr)
    assert (excinfo.value.line, excinfo.value.column) == (2, 3)


def test_original_column_trailing_newline_consistent() -> None:
    tr = load_locales()["tr"]
    a = translate("eğer Doğru:\n    geç", tr).original_column(3, 8)
    b = translate("eğer Doğru:\n    geç\n", tr).original_column(3, 8)
    assert a == b


def test_locale_dataclass_validates_on_construction() -> None:
    from polyglot_python.translator import Locale

    with pytest.raises(LocaleError):
        Locale(
            code="xx",
            name="Fake",
            keywords={"if": "evil\nimport os"},
            messages={},
        )


def test_locale_validation_rejects_nfkc_and_soft_keywords() -> None:
    import keyword as _kw

    from polyglot_python.translator import _validate_keywords

    base = {word: word for word in _kw.kwlist}
    hostile = dict(base)
    hostile["if"] = "ｉｆ"  # fullwidth if -> NFKC keyword
    with pytest.raises(LocaleError):
        _validate_keywords("xx", hostile)
    hostile2 = dict(base)
    hostile2["if"] = "match"  # soft keyword
    with pytest.raises(LocaleError):
        _validate_keywords("xx", hostile2)


def test_cli_source_oversize_is_clean_failure(tmp_path) -> None:  # type: ignore[no-untyped-def]
    src = tmp_path / "huge.tr"
    src.write_bytes(b"x" * 1_000_001)
    assert cli.main(["check", str(src)]) == 1


def test_walk_skips_symlinked_dirs_and_files(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from polyglot_python.cli import _collect, _is_link_or_reparse

    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.tr").write_text("eğer Doğru:\n    geç\n", encoding="utf-8")
    tree = tmp_path / "tree"
    tree.mkdir()
    try:
        (tree / "linked").symlink_to(outside, target_is_directory=True)
        (tree / "direct-link.tr").symlink_to(outside / "secret.tr")
    except OSError:
        pytest.skip("symlink creation unavailable on this platform")
    assert _is_link_or_reparse(str(tree / "linked")) is True
    assert _is_link_or_reparse(str(tree / "missing-path.tr")) is False
    files, errors = _collect([str(tree)])
    assert files == []
    assert errors


def test_cli_output_cleanup_failure_still_preserves(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    src = tmp_path / "prog.tr"
    src.write_text("eğer Doğru:\n    geç\n", encoding="utf-8")
    out = tmp_path / "out.py"
    out.write_text("previous-good-output\n", encoding="utf-8")

    def fail_replace(src_path, dst_path):  # type: ignore[no-untyped-def]
        raise OSError("disk full")

    def fail_unlink(path):  # type: ignore[no-untyped-def]
        raise OSError("unlink refused")

    monkeypatch.setattr("os.replace", fail_replace)
    monkeypatch.setattr("os.unlink", fail_unlink)
    assert cli.main(["translate", "--lang", "tr", "-o", str(out), str(src)]) == 1
    assert out.read_text(encoding="utf-8") == "previous-good-output\n"


def test_locale_code_and_name_guards() -> None:
    from polyglot_python.translator import Locale

    valid_messages = {
        "syntax_error": "x", "runtime_error": "y", "token_error": "z",
    }
    with pytest.raises(LocaleError, match="code"):
        Locale(code="", name="X", keywords={}, messages=valid_messages)
    with pytest.raises(LocaleError, match="name"):
        Locale(code="xx", name="", keywords={}, messages=valid_messages)


def test_original_column_untouched_line_passthrough() -> None:
    tr = load_locales()["tr"]
    out = translate("x = 1\neğer Doğru:\n    geç\n", tr)
    assert out.original_column(1, 3) == 3


def test_tokenize_error_branches(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import polyglot_python.translator as translator_module

    def raise_encode(lines):  # type: ignore[no-untyped-def]
        raise UnicodeEncodeError("utf-8", "", 0, 1, "surrogates not allowed")

    monkeypatch.setattr(translator_module.tokenize, "generate_tokens", raise_encode)
    with pytest.raises(TokenizeFailure) as excinfo:
        translate("x = 1\n", None)
    assert (excinfo.value.line, excinfo.value.column) == (1, 1)

    def raise_syntax(lines):  # type: ignore[no-untyped-def]
        raise SyntaxError("bad token", ("<string>", 2, 5, "x"))

    monkeypatch.setattr(translator_module.tokenize, "generate_tokens", raise_syntax)
    with pytest.raises(TokenizeFailure) as excinfo2:
        translate("x = 1\n", None)
    assert (excinfo2.value.line, excinfo2.value.column) == (2, 5)

    def raise_plain(lines):  # type: ignore[no-untyped-def]
        raise ValueError("plain tokenizer failure")

    monkeypatch.setattr(translator_module.tokenize, "generate_tokens", raise_plain)
    with pytest.raises(TokenizeFailure) as excinfo3:
        translate("x = 1\n", None)
    assert (excinfo3.value.line, excinfo3.value.column) == (1, 1)


def test_positioned_probe_memory_error_returns_original() -> None:
    import builtins

    from polyglot_python import cli as cli_module

    tr = load_locales()["tr"]
    translation = translate("eğer Doğru:\n    geç\n", tr)
    original = SyntaxError("original")
    real_compile = builtins.compile

    def boom(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise MemoryError("parser stack overflowed")

    builtins.compile = boom  # type: ignore[misc]
    try:
        result = cli_module._positioned_syntax_error(translation, original)
    finally:
        builtins.compile = real_compile
    assert result is original


def test_cli_memory_error_is_clean_failure(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    src = tmp_path / "deep.tr"
    src.write_text("x = " + "-" * 100000 + "1\n", encoding="utf-8")
    assert cli.main(["check", str(src)]) == 1


def test_cli_run_restores_path_even_if_program_replaces_it(tmp_path) -> None:  # type: ignore[no-untyped-def]
    src = tmp_path / "prog.tr"
    src.write_text("import sys\nsys.path = None\nprint(1)\n", encoding="utf-8")
    assert cli.main(["run", "--lang", "tr", str(src)]) == 0


def test_cli_output_write_failure_preserves_existing_file(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    src = tmp_path / "prog.tr"
    src.write_text("eğer Doğru:\n    geç\n", encoding="utf-8")
    out = tmp_path / "out.py"
    out.write_text("previous-good-output\n", encoding="utf-8")

    def fail_replace(src_path, dst_path):  # type: ignore[no-untyped-def]
        raise OSError("disk full")

    monkeypatch.setattr("os.replace", fail_replace)
    rc = cli.main(["translate", "--lang", "tr", "-o", str(out), str(src)])
    assert rc == 1
    assert out.read_text(encoding="utf-8") == "previous-good-output\n"
    assert list(tmp_path.glob("*.tmp-partial")) == []
