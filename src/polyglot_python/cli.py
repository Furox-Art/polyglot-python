"""Command line interface for polyglot-python."""

from __future__ import annotations

import argparse
import builtins
import contextlib
import keyword
import os
import sys
import traceback
import types
from collections.abc import Mapping, Sequence
from importlib.machinery import SourceFileLoader
from types import CodeType
from typing import cast

from . import __version__
from .translator import (
    Locale,
    LocaleError,
    TokenizeFailure,
    Translation,
    has_locale_suffix,
    load_locales,
    resolve_locale,
    translate,
)


class _Failure(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _load_locales_or_fail() -> Mapping[str, Locale]:
    """Load the locale table, converting LocaleError to a clean _Failure."""
    try:
        return load_locales()
    except LocaleError as exc:
        raise _Failure(str(exc)) from exc


_MISSING = object()
_PROBE_FILENAME = "<polyglot-python>"


def _configure_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        with contextlib.suppress(ValueError, OSError):
            reconfigure(encoding="utf-8", errors="backslashreplace", newline="\n")


def _message(locale: Locale | None, key: str, fallback: str) -> str:
    if locale is None:
        return fallback
    return locale.messages.get(key, fallback)


MAX_SOURCE_BYTES = 1_000_000


def _read_source(path: str) -> str:
    try:
        with open(path, "rb") as handle:
            raw = handle.read(MAX_SOURCE_BYTES + 1)
        if len(raw) > MAX_SOURCE_BYTES:
            raise _Failure(
                f"cannot read {path}: source exceeds the maximum size of {MAX_SOURCE_BYTES} bytes"
            )
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise _Failure(
            f"cannot decode {path} as UTF-8: {exc.reason} at byte {exc.start}"
        ) from exc
    except (OSError, ValueError) as exc:
        reason = getattr(exc, "strerror", None) or str(exc)
        raise _Failure(f"cannot read {path}: {reason}") from exc


def _find_locale(locales: Mapping[str, Locale], code: str) -> Locale:
    locale = locales.get(code)
    if locale is None:
        available = ", ".join(sorted(locales))
        raise _Failure(f"unknown locale {code!r}; available: {available}")
    return locale


def _without_cwd(entries: Sequence[str]) -> list[str]:
    """Drop every ``sys.path`` entry that resolves to the working directory.

    ``python -m polyglot_python`` puts the working directory on ``sys.path``,
    and ``PYTHONPATH`` or an interactive ``''`` entry can put it there too.
    ``python FILE`` never does, so leaving it in place would let a module that
    happens to sit in the user's directory (for example ``polyglot_python.py``)
    shadow the installed package or the standard library inside the program.
    """
    cwd = os.path.normcase(os.path.realpath(os.getcwd()))
    return [
        entry for entry in entries if os.path.normcase(os.path.realpath(entry)) != cwd
    ]


def _prepare(
    path: str, lang: str | None, *, lang_is_default: bool = False
) -> tuple[Locale | None, Translation]:
    text = _read_source(path)
    code = resolve_locale(None, text, path) if lang_is_default else None
    if code is None:
        code = resolve_locale(lang, text, path)
    locale: Locale | None = None
    if code is not None:
        locale = _find_locale(_load_locales_or_fail(), code)
    try:
        translation = translate(text, locale)
    except TokenizeFailure as exc:
        prefix = _message(locale, "token_error", "Tokenization error")
        raise _Failure(
            f"{prefix}: {path}:{exc.line}:{exc.column}: {exc.detail}"
        ) from exc
    return locale, translation


def _positioned_syntax_error(
    translation: Translation, error: SyntaxError
) -> SyntaxError:
    """Recompile under a filename that is not the localized file.

    ``compile`` loads the error line from the file named by its filename
    argument, so the localized file would shift offsets that belong to the
    translated source.
    """
    try:
        compile(translation.python, _PROBE_FILENAME, "exec", dont_inherit=True)
    except SyntaxError as exc:
        return exc
    except (RecursionError, MemoryError):
        return error
    return error


def _compile(
    path: str, locale: Locale | None, translation: Translation
) -> CodeType | None:
    try:
        return compile(translation.python, path, "exec", dont_inherit=True)
    except (RecursionError, MemoryError):
        prefix = _message(locale, "syntax_error", "Syntax error")
        print(
            f"{prefix}: {path}: source is nested too deeply to compile", file=sys.stderr
        )
        return None
    except SyntaxError as error:
        exc = _positioned_syntax_error(translation, error)
    lineno = exc.lineno or 1
    column = translation.original_column(lineno, exc.offset or 1)
    prefix = _message(locale, "syntax_error", "Syntax error")
    print(
        f"{prefix}: {path}:{lineno}:{column}: {exc.msg}",
        file=sys.stderr,
    )
    return None


def _run(namespace: argparse.Namespace) -> int:
    try:
        locale, translation = _prepare(namespace.file, namespace.lang)
    except _Failure as exc:
        print(f"polyglot-python: {exc.message}", file=sys.stderr)
        return 1

    code = _compile(namespace.file, locale, translation)
    if code is None:
        return 1

    module = types.ModuleType("__main__")
    module.__file__ = os.path.abspath(namespace.file)
    # Only Python versions before 3.15 expose __cached__ on script modules.
    legacy_metadata = {"__cached__": None} if sys.version_info < (3, 15) else {}
    module.__dict__.update(legacy_metadata)
    module.__loader__ = SourceFileLoader("__main__", module.__file__)
    module.__dict__["__builtins__"] = builtins
    script_dir = os.path.dirname(module.__file__)
    saved_main = sys.modules.get("__main__", _MISSING)
    saved_path = list(sys.path)
    saved_argv = sys.argv
    sys.modules["__main__"] = module
    sys.path[:] = [script_dir, *_without_cwd(saved_path)]
    sys.argv = [namespace.file, *namespace.args]
    try:
        exec(code, module.__dict__)
    except SystemExit as exc:
        if exc.code is None:
            return 0
        if isinstance(exc.code, int):
            return exc.code
        print(exc.code, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        raise
    except Exception as exc:
        prefix = _message(locale, "runtime_error", "Runtime error")
        print(f"{prefix}: {namespace.file}", file=sys.stderr)
        frames = exc.__traceback__
        traceback.print_exception(
            type(exc), exc, frames.tb_next if frames is not None else None
        )
        return 1
    finally:
        sys.argv = saved_argv
        try:
            sys.path[:] = saved_path
        except (TypeError, AttributeError):
            # The executed program replaced sys.path with a non-sequence
            # (e.g. None): plain assignment restores without masking the
            # program's own result/exit code.
            sys.path = saved_path
        if saved_main is _MISSING:
            sys.modules.pop("__main__", None)
        else:
            sys.modules["__main__"] = cast(types.ModuleType, saved_main)
    return 0


def _is_link_or_reparse(path: str) -> bool:
    """True for symlinks and Windows reparse points (junctions included).

    ``os.path.islink`` misses junctions, and ``os.walk(followlinks=False)``
    still descends into them, so directory collection checks the raw
    reparse-point attribute (FILE_ATTRIBUTE_REPARSE_POINT = 0x400) too.
    """
    if os.path.islink(path):
        return True
    try:
        st = os.stat(path, follow_symlinks=False)
    except OSError:
        return False
    return bool(getattr(st, "st_file_attributes", 0) & 0x400)


def _entry_is_link_or_reparse(entry: os.DirEntry[str]) -> bool:
    """DirEntry form of _is_link_or_reparse without a redundant stat.

    ``is_symlink`` uses the cached directory-entry type on POSIX (and the
    FindFirstFile data on Windows); only Windows still needs the lstat
    reparse-attribute check for junctions.
    """
    if entry.is_symlink():
        return True
    if os.name != "nt":
        return False
    return _is_link_or_reparse(entry.path)


def _collect(paths: Sequence[str]) -> tuple[list[str], list[str]]:
    files: list[str] = []
    errors: list[str] = []
    for raw in paths:
        if not os.path.isdir(raw):
            files.append(raw)
            continue
        found: list[str] = []
        # Iterative scandir traversal (sorted, depth-first like os.walk):
        # DirEntry type queries use cached readdir data, avoiding a stat
        # per entry on POSIX; Windows still lstat-checks reparse points so
        # collection cannot escape the tree through junctions.
        stack = [raw]
        while stack:
            root = stack.pop()
            try:
                with os.scandir(root) as iterator:
                    entries = sorted(iterator, key=lambda entry: entry.name)
            except OSError as exc:
                errors.append(
                    f"cannot read directory {exc.filename}: {exc.strerror or exc}"
                )
                continue
            subdirs: list[str] = []
            for entry in entries:
                if entry.name.startswith("."):
                    continue
                if _entry_is_link_or_reparse(entry):
                    continue
                if entry.is_dir(follow_symlinks=False):
                    subdirs.append(entry.path)
                elif has_locale_suffix(entry.path):
                    found.append(entry.path)
            stack.extend(reversed(subdirs))
        if not found:
            errors.append(f"no localized files in {raw}")
        files.extend(found)
    return files, errors


def _check(namespace: argparse.Namespace) -> int:
    files, errors = _collect(namespace.files)
    direct_paths = {p for p in namespace.files if not os.path.isdir(p)}
    ok = not errors
    for message in errors:
        print(f"polyglot-python: {message}", file=sys.stderr)
    for path in files:
        try:
            locale, translation = _prepare(
                path, namespace.lang, lang_is_default=path not in direct_paths
            )
        except _Failure as exc:
            print(f"polyglot-python: {exc.message}", file=sys.stderr)
            ok = False
            continue
        if _compile(path, locale, translation) is None:
            ok = False
    return 0 if ok else 1


def _translate(namespace: argparse.Namespace) -> int:
    try:
        _, translation = _prepare(namespace.file, namespace.lang)
    except _Failure as exc:
        print(f"polyglot-python: {exc.message}", file=sys.stderr)
        return 1

    if namespace.output:
        tmp_name: str | None = None
        try:
            # Temp file in the same directory + atomic replace: a failed
            # write must never truncate a previous good output in place.
            import tempfile

            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="",
                dir=os.path.dirname(os.path.abspath(namespace.output)),
                suffix=".tmp-partial",
                delete=False,
            ) as handle:
                tmp_name = handle.name
                handle.write(translation.python)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, namespace.output)
            tmp_name = None
        except (OSError, ValueError) as exc:
            reason = getattr(exc, "strerror", None) or str(exc)
            print(
                f"polyglot-python: cannot write {namespace.output}: {reason}",
                file=sys.stderr,
            )
            return 1
        finally:
            if tmp_name is not None:
                with contextlib.suppress(OSError):
                    os.unlink(tmp_name)
    else:
        sys.stdout.write(translation.python)
    return 0


def _locales(_namespace: argparse.Namespace) -> int:
    locales = _load_locales_or_fail()
    print(f"{'code':<6}{'name':<18}keywords")
    for code in sorted(locales):
        locale = locales[code]
        print(f"{code:<6}{locale.name:<18}{len(locale.keywords)}")
    return 0


def _keywords(namespace: argparse.Namespace) -> int:
    locales = _load_locales_or_fail()
    try:
        locale = _find_locale(
            locales, namespace.code.strip().removeprefix("\ufeff").strip().lower()
        )
    except _Failure as exc:
        print(f"polyglot-python: {exc.message}", file=sys.stderr)
        return 1
    width = max(len(word) for word in keyword.kwlist)
    print(f"{'python':<{width}}  {locale.name}")
    for word in keyword.kwlist:
        print(f"{word:<{width}}  {locale.keywords[word]}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="polyglot-python",
        description="Write Python in your own language: deterministic keyword translation.",
    )
    parser.add_argument(
        "--version", action="version", version=f"polyglot-python {__version__}"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    run = subparsers.add_parser("run", help="translate and execute a program")
    run.add_argument("file", help="localized source file")
    run.add_argument("--lang", metavar="CODE", help="locale code, e.g. tr")
    run.add_argument(
        "args",
        nargs=argparse.REMAINDER,
        help="arguments passed to the program",
    )
    run.set_defaults(handler=_run)

    transform = subparsers.add_parser("translate", help="print the Python translation")
    transform.add_argument("file", help="localized source file")
    transform.add_argument("--lang", metavar="CODE", help="locale code, e.g. tr")
    transform.add_argument(
        "-o", "--output", metavar="PATH", help="write the translation to PATH"
    )
    transform.set_defaults(handler=_translate)

    check = subparsers.add_parser(
        "check", help="translate and compile programs without running them"
    )
    check.add_argument(
        "files",
        nargs="+",
        metavar="PATH",
        help="localized source files, or directories to search",
    )
    check.add_argument("--lang", metavar="CODE", help="locale code, e.g. tr")
    check.set_defaults(handler=_check)

    listing = subparsers.add_parser("locales", help="list bundled locales")
    listing.set_defaults(handler=_locales)

    keywords = subparsers.add_parser(
        "keywords", help="print a locale's keyword mapping"
    )
    keywords.add_argument("code", help="locale code, e.g. tr")
    keywords.set_defaults(handler=_keywords)

    return parser


def _silence_broken_stdout() -> None:
    devnull = os.open(os.devnull, os.O_WRONLY)
    try:
        os.dup2(devnull, sys.stdout.fileno())
    except (OSError, ValueError):
        pass
    finally:
        os.close(devnull)


def main(argv: Sequence[str] | None = None) -> int:
    _configure_console()
    parser = build_parser()
    namespace = parser.parse_args(argv)
    try:
        return namespace.handler(namespace)
    except BrokenPipeError:
        _silence_broken_stdout()
        return 1


if __name__ == "__main__":
    sys.exit(main())
