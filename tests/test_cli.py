import keyword
import os
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

import polyglot_python
from polyglot_python.cli import _configure_console, _positioned_syntax_error, main

TR_PROGRAM = (
    "fonksiyon topla(a, b):\n"
    "    döndür a + b\n"
    "\n"
    "print(topla(2, 3))\n"
)


def _write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_run_uses_suffix(tmp_path, capsys):
    path = _write(tmp_path, "program.tr", TR_PROGRAM)
    assert main(["run", str(path)]) == 0
    assert capsys.readouterr().out.strip() == "5"


def test_run_explicit_lang_before_file(tmp_path, capsys):
    path = _write(tmp_path, "program.txt", TR_PROGRAM)
    assert main(["run", "--lang", "tr", str(path)]) == 0
    assert capsys.readouterr().out.strip() == "5"


def test_run_reads_directive(tmp_path, capsys):
    path = _write(tmp_path, "program.txt", "# polyglot-python: tr\n" + TR_PROGRAM)
    assert main(["run", str(path)]) == 0
    assert capsys.readouterr().out.strip() == "5"


def test_run_reads_directive_after_shebang(tmp_path, capsys):
    source = (
        "#!/usr/bin/env polyglot-python run\n# polyglot-python: tr\n" + TR_PROGRAM
    )
    path = _write(tmp_path, "program.txt", source)
    assert main(["run", str(path)]) == 0
    assert capsys.readouterr().out.strip() == "5"


def test_run_passes_program_arguments(tmp_path, capsys):
    source = "içe_aktar sys\nprint(sys.argv[1])\n"
    path = _write(tmp_path, "args.tr", source)
    assert main(["run", str(path), "merhaba"]) == 0
    assert capsys.readouterr().out.strip() == "merhaba"


def test_run_propagates_exit_code(tmp_path):
    source = "içe_aktar sys\nsys.exit(3)\n"
    path = _write(tmp_path, "exit.tr", source)
    assert main(["run", str(path)]) == 3


def test_run_imports_sibling_modules(tmp_path, capsys):
    (tmp_path / "helper.py").write_text(
        "def answer():\n    return 42\n", encoding="utf-8"
    )
    path = _write(tmp_path, "main.tr", "içe_aktar helper\nprint(helper.answer())\n")
    assert main(["run", str(path)]) == 0
    assert capsys.readouterr().out.strip() == "42"
    assert str(tmp_path) not in sys.path


def test_run_does_not_import_from_the_working_directory(monkeypatch, tmp_path, capsys):
    app = tmp_path / "app"
    app.mkdir()
    (tmp_path / "cwd_shadow.py").write_text("VALUE = 1\n", encoding="utf-8")
    path = _write(app, "program.tr", "içe_aktar cwd_shadow\nprint(cwd_shadow.VALUE)\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.syspath_prepend("")
    saved = list(sys.path)
    assert main(["run", str(path)]) == 1
    error = capsys.readouterr().err
    assert "ModuleNotFoundError" in error
    assert "cwd_shadow" in error
    assert sys.path == saved


def test_check_relative_import_compiles(tmp_path, capsys):
    path = _write(tmp_path, "relative.tr", "dan . içe_aktar yardımcı\n")
    assert main(["check", str(path)]) == 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


def test_run_registers_main_module(tmp_path, capsys):
    source = (
        "içe_aktar sys\n"
        'print(sys.modules["__main__"] is sys.modules[__name__])\n'
        'eğer __name__ == "__main__":\n'
        '    print("guard")\n'
    )
    path = _write(tmp_path, "main.tr", source)
    saved_argv = sys.argv
    saved_main = sys.modules["__main__"]
    assert main(["run", str(path)]) == 0
    assert capsys.readouterr().out.split() == ["True", "guard"]
    assert sys.argv is saved_argv
    assert sys.modules["__main__"] is saved_main


def test_run_without_existing_main_module(monkeypatch, tmp_path, capsys):
    monkeypatch.delitem(sys.modules, "__main__")
    path = _write(tmp_path, "ok.tr", "print(1)\n")
    assert main(["run", str(path)]) == 0
    assert capsys.readouterr().out.strip() == "1"
    assert "__main__" not in sys.modules


def test_run_syntax_error_is_localized(tmp_path, capsys):
    path = _write(tmp_path, "broken.tr", "eğer Doğru\n    geç\n")
    assert main(["run", str(path)]) == 1
    error = capsys.readouterr().err
    assert "Sözdizimi hatası" in error
    assert "broken.tr:1:" in error


def test_run_runtime_error_is_localized(tmp_path, capsys):
    path = _write(tmp_path, "boom.tr", "print(1 / 0)\n")
    assert main(["run", str(path)]) == 1
    error = capsys.readouterr().err
    assert "Çalışma zamanı hatası" in error
    assert "ZeroDivisionError" in error


def test_run_traceback_matches_cpython_frames(tmp_path, capsys):
    english_source = (
        "def inner():\n"
        "    return 1 / 0\n"
        "\n"
        "def outer():\n"
        "    return inner()\n"
        "\n"
        "outer()\n"
    )
    localized_source = (
        "fonksiyon inner():\n"
        "    döndür 1 / 0\n"
        "\n"
        "fonksiyon outer():\n"
        "    döndür inner()\n"
        "\n"
        "outer()\n"
    )
    english = _write(tmp_path, "boom.py", english_source)
    localized = _write(tmp_path, "boom.tr", localized_source)
    cpython = subprocess.run(
        [sys.executable, str(english)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert cpython.returncode == 1

    def frames(text):
        return [
            line.strip().split('", ', 1)[1]
            for line in text.splitlines()
            if line.strip().startswith('File "')
        ]

    assert main(["run", str(localized)]) == 1
    error = capsys.readouterr().err
    assert frames(error) == frames(cpython.stderr)
    assert "polyglot_python" not in error


_METADATA_PROBE = (
    "içe_aktar os, sys\n"
    "\n"
    'print("name", __name__)\n'
    'print("package", __package__)\n'
    'print("spec", __spec__)\n'
    'print("cached", __cached__ if "__cached__" in globals() else "<unset>")\n'
    'print("loader", type(__loader__).__name__)\n'
    'print("loader_name", __loader__.name)\n'
    'print("loader_file", __loader__.get_filename() == __file__)\n'
    'print("builtins", type(__builtins__).__name__)\n'
    'print("builtins_module", __builtins__ is sys.modules["builtins"])\n'
    'print("file_absolute", os.path.isabs(__file__))\n'
    'print("main_alias", sys.modules["__main__"] is sys.modules[__name__])\n'
)


def test_run_main_metadata_matches_cpython(tmp_path, capsys):
    english_source = _METADATA_PROBE.replace("içe_aktar", "import")
    english = _write(tmp_path, "meta.py", english_source)
    localized = _write(tmp_path, "meta.tr", _METADATA_PROBE)
    cpython = subprocess.run(
        [sys.executable, str(english)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert cpython.returncode == 0
    assert main(["run", str(localized)]) == 0
    assert capsys.readouterr().out == cpython.stdout


def test_unknown_locale(tmp_path, capsys):
    path = _write(tmp_path, "program.txt", "print(1)\n")
    assert main(["run", "--lang", "xx", str(path)]) == 1
    assert "unknown locale" in capsys.readouterr().err


def test_missing_file(capsys):
    assert main(["run", "does-not-exist.tr"]) == 1
    assert "cannot read" in capsys.readouterr().err


def test_check_valid_program_does_not_execute(tmp_path, capsys):
    path = _write(tmp_path, "ok.tr", 'print("ran")\n')
    assert main(["check", str(path)]) == 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


def test_check_syntax_error_is_localized(tmp_path, capsys):
    path = _write(tmp_path, "broken.tr", "eğer Doğru\n    geç\n")
    assert main(["check", str(path)]) == 1
    error = capsys.readouterr().err
    assert "Sözdizimi hatası" in error
    assert "broken.tr:1:" in error


def test_check_syntax_error_column_maps_to_localized_line(tmp_path, capsys):
    path = _write(tmp_path, "column.tr", "eğer değil :\n    geç\n")
    assert main(["check", str(path)]) == 1
    assert "column.tr:1:12:" in capsys.readouterr().err

    path = _write(tmp_path, "offset.tr", "fonksiyon f():\n    döndür 1 +\n")
    assert main(["check", str(path)]) == 1
    assert "offset.tr:2:14:" in capsys.readouterr().err


def test_positioned_syntax_error_keeps_error_when_recompile_succeeds():
    translation = polyglot_python.translate(
        "geç\n", polyglot_python.load_locales()["tr"]
    )
    error = SyntaxError("original")
    assert _positioned_syntax_error(translation, error) is error


def test_positioned_syntax_error_still_uses_the_probe_filename():
    translation = polyglot_python.translate(
        "eğer Doğru\n    geç\n", polyglot_python.load_locales()["tr"]
    )
    error = _positioned_syntax_error(translation, SyntaxError("original"))
    assert error.filename == "<polyglot-python>"
    assert error.lineno == 1
    assert error.msg == "expected ':'"


def test_run_evaluates_annotations_without_a_user_future_import(tmp_path, capsys):
    path = _write(
        tmp_path,
        "annotations.py",
        "def f(a: int) -> int:\n    return a\nprint(f.__annotations__)\n",
    )
    assert main(["run", str(path)]) == 0
    assert (
        capsys.readouterr().out.strip()
        == "{'a': <class 'int'>, 'return': <class 'int'>}"
    )


def test_run_walrus_annotation_follows_the_language_rule(tmp_path, capsys):
    path = _write(tmp_path, "walrus.py", "x: (y := int) = 1\nprint(y)\n")
    if sys.version_info >= (3, 14):
        # PEP 649 compiles annotations in their own scope, where a named
        # expression is rejected; the CLI must surface that real syntax error.
        assert main(["run", str(path)]) == 1
        assert "named expression cannot be used within an annotation" in (
            capsys.readouterr().err
        )
        return
    assert main(["run", str(path)]) == 0
    assert capsys.readouterr().out.strip() == "<class 'int'>"


def test_run_honours_an_explicit_user_future_import(tmp_path, capsys):
    path = _write(
        tmp_path,
        "future.py",
        "from __future__ import annotations\nx: int = 1\nprint(__annotations__)\n",
    )
    assert main(["run", str(path)]) == 0
    assert capsys.readouterr().out.strip() == "{'x': 'int'}"


def test_check_localized_walrus_annotation_follows_the_language_rule(tmp_path, capsys):
    path = _write(tmp_path, "walrus.tr", "x: (y := int) = 1\nprint(y)\n")
    if sys.version_info >= (3, 14):
        # The localized source translates to the same annotation, so the check
        # must report the language's own rejection instead of a translation
        # artefact.
        assert main(["check", str(path)]) == 1
        assert "named expression cannot be used within an annotation" in (
            capsys.readouterr().err
        )
        return
    assert main(["check", str(path)]) == 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


def test_run_localized_program_reports_positioned_syntax_error(tmp_path, capsys):
    path = _write(tmp_path, "probe.tr", "eğer Doğru\n    geç\n")
    assert main(["run", str(path)]) == 1
    error = capsys.readouterr().err
    assert "Sözdizimi hatası" in error
    assert "probe.tr:1:" in error


def test_check_missing_file(capsys):
    assert main(["check", "does-not-exist.tr"]) == 1
    assert "cannot read" in capsys.readouterr().err


def test_check_multiple_files(tmp_path, capsys):
    ok = _write(tmp_path, "ok.tr", "print(1)\n")
    broken = _write(tmp_path, "broken.tr", "eğer Doğru\n    geç\n")
    assert main(["check", str(ok), str(broken)]) == 1
    error = capsys.readouterr().err
    assert "Sözdizimi hatası" in error
    assert "broken.tr:1:" in error


def test_check_multiple_files_all_valid(tmp_path, capsys):
    first = _write(tmp_path, "a.tr", "print(1)\n")
    second = _write(tmp_path, "b.txt", "print(2)\n")
    assert main(["check", "--lang", "tr", str(first), str(second)]) == 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


def test_check_reports_each_failure(tmp_path, capsys):
    broken = _write(tmp_path, "broken.tr", "eğer Doğru\n    geç\n")
    missing = tmp_path / "missing.tr"
    assert main(["check", str(broken), str(missing)]) == 1
    error = capsys.readouterr().err
    assert "broken.tr" in error
    assert "missing.tr" in error


def test_check_directory_finds_localized_files(tmp_path, capsys):
    nested = tmp_path / "pkg"
    nested.mkdir()
    _write(tmp_path, "a.tr", "print(1)\n")
    (nested / "b.es").write_text("print(2)\n", encoding="utf-8")
    (nested / "notes.py").write_text("print(\n", encoding="utf-8")
    (tmp_path / ".secret.tr").write_text("eğer Doğru\n", encoding="utf-8")
    hidden = tmp_path / ".hidden"
    hidden.mkdir()
    (hidden / "c.tr").write_text("eğer Doğru\n", encoding="utf-8")
    assert main(["check", str(tmp_path)]) == 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


def test_check_directory_reports_broken_file(tmp_path, capsys):
    nested = tmp_path / "sub"
    nested.mkdir()
    (nested / "broken.tr").write_text("eğer Doğru\n    geç\n", encoding="utf-8")
    assert main(["check", str(tmp_path)]) == 1
    assert "broken.tr:1:" in capsys.readouterr().err


def test_check_directory_without_localized_files(tmp_path, capsys):
    (tmp_path / "notes.py").write_text("print(1)\n", encoding="utf-8")
    assert main(["check", str(tmp_path)]) == 1
    assert "no localized files" in capsys.readouterr().err


def test_translate_to_stdout(tmp_path, capsys):
    path = _write(tmp_path, "program.tr", TR_PROGRAM)
    assert main(["translate", "--lang", "tr", str(path)]) == 0
    assert capsys.readouterr().out == (
        "def topla(a, b):\n"
        "    return a + b\n"
        "\n"
        "print(topla(2, 3))\n"
    )


class _BrokenStdout:
    def write(self, text):
        raise BrokenPipeError

    def flush(self):
        raise BrokenPipeError

    def fileno(self):
        raise OSError("no file descriptor")


def test_translate_broken_pipe_is_quiet(tmp_path, monkeypatch, capsys):
    path = _write(tmp_path, "program.tr", TR_PROGRAM)
    monkeypatch.setattr(sys, "stdout", _BrokenStdout())
    assert main(["translate", str(path)]) == 1
    assert capsys.readouterr().err == ""


def test_translate_to_file(tmp_path):
    path = _write(tmp_path, "program.tr", TR_PROGRAM)
    output = tmp_path / "program.py"
    assert main(["translate", str(path), "-o", str(output)]) == 0
    assert output.read_text(encoding="utf-8") == (
        "def topla(a, b):\n"
        "    return a + b\n"
        "\n"
        "print(topla(2, 3))\n"
    )


def test_locales_lists_all_codes(capsys):
    assert main(["locales"]) == 0
    output = capsys.readouterr().out
    locales = polyglot_python.load_locales()
    expected_lines = [f"{'code':<6}{'name':<18}keywords"] + [
        f"{code:<6}{locales[code].name:<18}{len(locales[code].keywords)}"
        for code in sorted(locales)
    ]
    assert output.splitlines() == expected_lines


def test_keywords_lists_mapping(capsys):
    assert main(["keywords", "TR"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split() == ["python", "Türkçe"]
    assert len(lines) == 1 + len(keyword.kwlist)
    mapping = dict(line.split() for line in lines[1:])
    assert mapping == dict(polyglot_python.load_locales()["tr"].keywords)
    assert list(mapping) == keyword.kwlist


def test_keywords_unknown_locale(capsys):
    assert main(["keywords", "xx"]) == 1
    error = capsys.readouterr().err
    assert "unknown locale" in error
    assert "available:" in error


def test_version(capsys):
    with pytest.raises(SystemExit) as caught:
        main(["--version"])
    assert caught.value.code == 0
    assert f"polyglot-python {polyglot_python.__version__}" in capsys.readouterr().out


def test_run_token_error_is_localized(tmp_path, capsys):
    path = _write(tmp_path, "unterminated.tr", 'metin = """açık\n')
    assert main(["run", str(path)]) == 1
    error = capsys.readouterr().err
    assert "Belirteç hatası" in error
    assert "unterminated.tr:1:10:" in error


def test_invalid_utf8_rejected(tmp_path, capsys):
    path = tmp_path / "bad.tr"
    path.write_bytes(b"print(1)\n\xff\n")
    assert main(["run", str(path)]) == 1
    assert "cannot decode" in capsys.readouterr().err


def test_translate_write_failure(tmp_path, capsys):
    path = _write(tmp_path, "program.tr", TR_PROGRAM)
    target = tmp_path / "missing-dir" / "out.py"
    assert main(["translate", str(path), "-o", str(target)]) == 1
    assert "cannot write" in capsys.readouterr().err


def test_run_exit_none(tmp_path):
    path = _write(tmp_path, "exit-none.tr", "içe_aktar sys\nsys.exit()\n")
    assert main(["run", str(path)]) == 0


def test_run_exit_string(tmp_path, capsys):
    path = _write(tmp_path, "exit-str.tr", 'içe_aktar sys\nsys.exit("dur")\n')
    assert main(["run", str(path)]) == 1
    assert "dur" in capsys.readouterr().err


def test_run_keyboard_interrupt_propagates(tmp_path):
    path = _write(tmp_path, "interrupt.tr", "raise KeyboardInterrupt\n")
    with pytest.raises(KeyboardInterrupt):
        main(["run", str(path)])


def test_module_entrypoint():
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(root / "src")
    env["PYTHONIOENCODING"] = "utf-8"
    result = subprocess.run(
        [sys.executable, "-m", "polyglot_python", "locales"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        check=False,
    )
    assert result.returncode == 0
    assert "tr" in result.stdout


def test_translate_missing_file(capsys):
    assert main(["translate", "does-not-exist.tr"]) == 1
    assert "cannot read" in capsys.readouterr().err


def test_errors_fall_back_to_english_without_locale(tmp_path, capsys):
    syntax = _write(tmp_path, "broken.py", "if True\n    pass\n")
    assert main(["run", str(syntax)]) == 1
    assert "Syntax error" in capsys.readouterr().err

    runtime = _write(tmp_path, "boom.py", "print(1 / 0)\n")
    assert main(["run", str(runtime)]) == 1
    assert "Runtime error" in capsys.readouterr().err


def test_configure_console_handles_streams(monkeypatch):
    calls = []

    class Missing:
        pass

    class Failing:
        def reconfigure(self, **kwargs):
            calls.append(kwargs)
            raise OSError("cannot reconfigure")

    monkeypatch.setattr(sys, "stdout", Missing())
    monkeypatch.setattr(sys, "stderr", Failing())
    _configure_console()
    assert calls == [{"encoding": "utf-8", "errors": "backslashreplace", "newline": "\n"}]


def test_cli_module_guard(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["polyglot-python", "locales"])
    with pytest.warns(RuntimeWarning), pytest.raises(SystemExit) as caught:
        runpy.run_module("polyglot_python.cli", run_name="__main__")
    assert caught.value.code == 0
    # Content, not just exit code: a guard reduced to sys.exit(0) prints
    # nothing and must fail here.
    out = capsys.readouterr().out
    assert out.splitlines()[0].startswith("code")
    assert "Türkçe" in out


def test_package_module_guard(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["polyglot-python", "locales"])
    with pytest.raises(SystemExit) as caught:
        runpy.run_module("polyglot_python", run_name="__main__")
    assert caught.value.code == 0
    out = capsys.readouterr().out
    assert out.splitlines()[0].startswith("code")
    assert "Türkçe" in out
