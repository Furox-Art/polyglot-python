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
