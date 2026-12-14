"""Locale-load failures surface as clean _Failure, walk errors are reported."""

from __future__ import annotations

from pathlib import Path

import pytest

from polyglot_python import cli
from polyglot_python.translator import LocaleError


def test_load_locales_failure_becomes_clean_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _boom() -> dict:
        raise LocaleError("bad locale table")

    monkeypatch.setattr(cli, "load_locales", _boom)
    with pytest.raises(cli._Failure, match="bad locale table"):
        cli._load_locales_or_fail()


def test_collect_reports_unreadable_directory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def fake_scandir(top):
        raise PermissionError(13, "Permission denied", str(top))

    monkeypatch.setattr(cli.os, "scandir", fake_scandir)
    _files, errors = cli._collect([str(tmp_path)])
    assert any("cannot read directory" in error for error in errors)


def test_entry_link_check_uses_reparse_probe_on_windows(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from types import SimpleNamespace

    monkeypatch.setattr(cli.os, "name", "nt")
    target = tmp_path / "file.py.txt"
    target.write_text("x", encoding="utf-8")
    entry = SimpleNamespace(is_symlink=lambda: False, path=str(target))
    assert cli._entry_is_link_or_reparse(entry) is False  # type: ignore[arg-type]


def test_is_link_or_reparse_true_for_links(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli.os.path, "islink", lambda path: True)
    assert cli._is_link_or_reparse("anything") is True


def test_is_link_or_reparse_stat_failure_is_false(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_stat(*args: object, **kwargs: object) -> None:
        raise OSError("simulated stat failure")

    monkeypatch.setattr(cli.os.path, "islink", lambda path: False)
    monkeypatch.setattr(cli.os, "stat", fail_stat)
    assert cli._is_link_or_reparse("anything") is False


def test_collect_skips_entries_flagged_as_links(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "a.py.txt").write_text("x", encoding="utf-8")
    monkeypatch.setattr(
        cli,
        "_entry_is_link_or_reparse",
        lambda entry: entry.name == "a.py.txt",
    )
    files, _errors = cli._collect([str(tmp_path)])
    assert str(tmp_path / "a.py.txt") not in files
