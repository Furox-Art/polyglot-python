"""Deterministic translation of localized Python keywords.

Only exact ``NAME`` tokens that match a locale keyword are rewritten. Strings
(including f-strings and t-strings), comments, numbers and attribute names stay
intact. Line numbers are preserved exactly, and a per-line column map lets
callers report positions against the original localized source.
"""

from __future__ import annotations

import io
import json
import keyword
import re
import tokenize
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from pathlib import Path
from types import MappingProxyType

_SUFFIX_LOCALES = {
    ".tr": "tr",
    ".es": "es",
    ".pt": "pt",
    ".de": "de",
    ".fr": "fr",
    ".zh": "zh",
    ".hi": "hi",
    ".ar": "ar",
    ".ru": "ru",
    ".it": "it",
    ".nl": "nl",
    ".pl": "pl",
    ".id": "id",
    ".vi": "vi",
    ".ja": "ja",
    ".ko": "ko",
    ".uk": "uk",
    ".ro": "ro",
    ".sv": "sv",
    ".el": "el",
}

_DIRECTIVE = re.compile(r"^#\s*polyglot-python:\s*([A-Za-z][A-Za-z0-9_-]*)\s*$")

# A UTF-8 byte order mark that survived decoding stays in the text as U+FEFF.
# CPython rejects it as an invalid non-printable character, and it would leak
# into every value this module hands back, so the public API drops a leading
# one on the way in.
_BOM = "\ufeff"

_MESSAGE_KEYS = (
    "syntax_error",
    "runtime_error",
    "token_error",
)

_SIGNIFICANT = (tokenize.NAME, tokenize.OP, tokenize.NUMBER, tokenize.STRING)
_INTERPOLATED_STRING_START = {tokenize.FSTRING_START, getattr(tokenize, "TSTRING_START", None)}
_INTERPOLATED_STRING_END = {tokenize.FSTRING_END, getattr(tokenize, "TSTRING_END", None)}
_EXPRESSION_END_OPS = frozenset({")", "]", "}", "..."})


class PolyglotError(Exception):
    """Base class for all polyglot-python errors."""


class LocaleError(PolyglotError):
    """Raised when locale data is malformed or a locale is unknown."""


class TokenizeFailure(PolyglotError):
    """Raised when the localized source cannot be tokenized."""

    def __init__(self, line: int, column: int, detail: str) -> None:
        super().__init__(detail)
        self.line = line
        self.column = column
        self.detail = detail


@dataclass(frozen=True)
class Locale:
    """A validated locale: Python keyword -> localized keyword."""

    code: str
    name: str
    keywords: Mapping[str, str]
    messages: Mapping[str, str]

    def __post_init__(self) -> None:
        # A Locale built directly from untrusted mappings gets exactly the
        # validation the bundled-table path runs: a keyword value carrying
        # newlines/code would otherwise be spliced verbatim into output.
        if not isinstance(self.code, str) or not self.code:
            raise LocaleError("locale code must be a non-empty string")
        if not isinstance(self.name, str) or not self.name:
            raise LocaleError(f"{self.code}: missing locale name")
        try:
            keywords = dict(self.keywords)
            messages = dict(self.messages)
        except (TypeError, ValueError) as exc:
            raise LocaleError(
                f"{self.code}: keywords and messages must be mappings"
            ) from exc
        object.__setattr__(
            self, "keywords", _validate_keywords(self.code, keywords)
        )
        object.__setattr__(
            self, "messages", _validate_messages(self.code, messages)
        )

    @property
    def reverse_keywords(self) -> dict[str, str]:
        result: dict[str, str] = {}
        for python_word, local in self.keywords.items():
            result[local] = python_word
            # CPython NFKC-normalizes identifiers, so NFD/NFKC spellings of
            # the same localized keyword must translate too.
            result.setdefault(unicodedata.normalize("NFD", local), python_word)
            result.setdefault(unicodedata.normalize("NFKC", local), python_word)
        return result


@dataclass(frozen=True)
class Translation:
    """A translated program plus its original-source column maps."""

    original: str
    python: str
    column_maps: tuple[tuple[int, ...], ...]

    def original_column(self, lineno: int, offset: int) -> int:
        """Map a 1-based translated column back to a 1-based original column.

        An empty map means the line was not touched, so the column is already
        correct. Out-of-range positions are clamped to the line bounds.
        """
        if not self.column_maps or lineno < 1:
            return offset
        index = min(lineno, len(self.column_maps)) - 1
        column_map = self.column_maps[index]
        if not column_map:
            return offset
        position = min(max(offset, 1), len(column_map)) - 1
        return column_map[position] + 1


def _ends_expression(token: tokenize.TokenInfo, reverse: Mapping[str, str]) -> bool:
    """Whether ``token`` can end an expression, so a following dot is an attribute dot."""
    if token.type in (tokenize.NAME, tokenize.NUMBER, tokenize.STRING):
        return reverse.get(token.string, token.string) != "from"
    return token.type in _INTERPOLATED_STRING_END or (
        token.type == tokenize.OP and token.string in _EXPRESSION_END_OPS
    )


def _tokenizes_as_name(word: str) -> bool:
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(word).readline))
    except (tokenize.TokenError, IndentationError):
        return False
    significant = [
        token
        for token in tokens
        if token.type not in (tokenize.ENDMARKER, tokenize.NEWLINE, tokenize.NL)
    ]
    return (
        len(significant) == 1
        and significant[0].type == tokenize.NAME
        and significant[0].string == word
    )


def _validate_keywords(code: str, raw: object) -> Mapping[str, str]:
    if not isinstance(raw, dict):
        raise LocaleError(f"{code}: keywords must be a JSON object")
    expected = set(keyword.kwlist)
    actual = set(raw)
    if actual != expected:
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        raise LocaleError(
            f"{code}: keywords must match Python keywords exactly "
            f"(missing={missing}, extra={extra})"
        )
    seen: dict[str, str] = {}
    for python_word in keyword.kwlist:
        local = raw[python_word]
        if not isinstance(local, str) or not local.isidentifier():
            raise LocaleError(
                f"{code}: {python_word!r} maps to an invalid identifier: {local!r}"
            )
        if keyword.iskeyword(local) and local != python_word:
            raise LocaleError(
                f"{code}: {python_word!r} maps to reserved Python keyword {local!r}"
            )
        normalized = unicodedata.normalize("NFKC", local)
        if normalized != local and (
            keyword.iskeyword(normalized) or normalized in keyword.softkwlist
        ):
            # CPython folds identifiers with NFKC: a fullwidth spelling of
            # a keyword (or soft keyword) becomes that keyword in output.
            raise LocaleError(
                f"{code}: {python_word!r} maps to {local!r}, which normalizes "
                f"to reserved Python keyword {normalized!r}"
            )
        if normalized in keyword.softkwlist and normalized not in keyword.kwlist:
            raise LocaleError(
                f"{code}: {python_word!r} maps to soft keyword {local!r}"
            )
        if local in seen:
            raise LocaleError(
                f"{code}: duplicate localized keyword {local!r} "
                f"for {seen[local]!r} and {python_word!r}"
            )
        if not _tokenizes_as_name(local):
            raise LocaleError(
                f"{code}: {python_word!r} maps to {local!r}, which this "
                "interpreter does not tokenize as one identifier "
                "(Python 3.12+ is required for Indic scripts)"
            )
        seen[local] = python_word
    return MappingProxyType(dict(raw))


def _validate_messages(code: str, raw: object) -> Mapping[str, str]:
    if not isinstance(raw, dict):
        raise LocaleError(f"{code}: messages must be a JSON object")
    if set(raw) != set(_MESSAGE_KEYS):
        raise LocaleError(
            f"{code}: messages must contain exactly {sorted(_MESSAGE_KEYS)}, "
            f"got {sorted(raw)}"
        )
    messages: dict[str, str] = {}
    for key in _MESSAGE_KEYS:
        value = raw.get(key)
        if not isinstance(value, str) or not value.strip():
            raise LocaleError(f"{code}: missing message {key!r}")
        messages[key] = value
    return MappingProxyType(messages)


@lru_cache(maxsize=1)
def load_locales() -> Mapping[str, Locale]:
    """Load and validate every bundled locale."""
    raw_text = resources.files("polyglot_python").joinpath("locales.json").read_text(
        encoding="utf-8"
    )
    return _parse_locales(raw_text)


def _parse_locales(raw_text: str) -> Mapping[str, Locale]:
    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise LocaleError(f"locales.json: invalid JSON: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("locales"), dict):
        raise LocaleError("locales.json: expected an object with a 'locales' object")
    locales: dict[str, Locale] = {}
    for code, entry in data["locales"].items():
        if not isinstance(entry, dict):
            raise LocaleError(f"{code}: locale entry must be a JSON object")
        name = entry.get("name")
        if not isinstance(name, str) or not name:
            raise LocaleError(f"{code}: missing locale name")
        locales[code] = Locale(
            code=code,
            name=name,
            keywords=_validate_keywords(code, entry.get("keywords")),
            messages=_validate_messages(code, entry.get("messages")),
        )
    return MappingProxyType(locales)


def has_locale_suffix(path: str) -> bool:
    """Whether the file name ends in a suffix that selects a locale."""
    return Path(path).suffix.lower() in _SUFFIX_LOCALES


def resolve_locale(
    explicit: str | None, text: str, filename: str | None = None
) -> str | None:
    """Resolve a locale code: --lang, then ``# polyglot-python: xx``, then suffix.

    The directive may sit on the line after a shebang. A leading byte order
    mark is ignored, both in ``explicit`` and in ``text``.
    """
    if explicit is not None:
        return explicit.strip().removeprefix(_BOM).strip().lower()
    lines = text.removeprefix(_BOM).splitlines()
    if lines and lines[0].startswith("#!"):
        lines = lines[1:]
    for line in lines[:2]:
        stripped = line.strip()
        match = _DIRECTIVE.match(stripped)
        if match:
            return match.group(1).lower()
        if not stripped.startswith("#"):
            break
    if filename:
        suffix = Path(filename).suffix.lower()
        if suffix in _SUFFIX_LOCALES:
            return _SUFFIX_LOCALES[suffix]
    return None


def _tokenize(normalized: str) -> list[tokenize.TokenInfo]:
    try:
        return list(tokenize.generate_tokens(io.StringIO(normalized).readline))
    except tokenize.TokenError as exc:
        detail = str(exc.args[0]) if exc.args else "tokenization failed"
        position = exc.args[1] if len(exc.args) > 1 else (1, 0)
        raise TokenizeFailure(
            int(position[0]), int(position[1]) + 1, detail
        ) from exc
    except IndentationError as exc:
        raise TokenizeFailure(exc.lineno or 1, exc.offset or 1, str(exc)) from exc
    except (SyntaxError, ValueError) as exc:
        line_no, col_no = 1, 1
        if isinstance(exc, UnicodeEncodeError):
            # Locate the first lone surrogate for a true position
            # instead of flattening every failure to 1:1.
            for idx, ch in enumerate(normalized):
                if 0xD800 <= ord(ch) <= 0xDFFF:
                    line_no = normalized.count("\n", 0, idx) + 1
                    col_no = idx - normalized.rfind("\n", 0, idx)
                    break
        elif isinstance(exc, SyntaxError):
            line_no = exc.lineno or 1
            col_no = exc.offset or 1
        raise TokenizeFailure(line_no, col_no, str(exc)) from exc


def translate(text: str, locale: Locale | None) -> Translation:
    """Translate localized keywords to Python keywords, deterministically.

    A leading byte order mark is dropped from both the original and the
    translated source, so the returned ``Translation`` never carries one.
    """
    original = text.removeprefix(_BOM)
    normalized = original.replace("\r\n", "\n").replace("\r", "\n")
    if locale is None:
        _tokenize(normalized)
        return Translation(
            original=original,
            python=normalized,
            column_maps=tuple(() for _ in normalized.split("\n")),
        )

    reverse = locale.reverse_keywords
    tokens = _tokenize(normalized)

    replacements: dict[int, list[tuple[int, int, str]]] = {}
    previous: tokenize.TokenInfo | None = None
    previous_is_attribute_name = False
    attribute_dot = False
    string_depth = 0
    for token in tokens:
        # Replacement fields carry NAME tokens, including inside nested strings.
        if token.type in _INTERPOLATED_STRING_START:
            string_depth += 1
            continue
        if string_depth:
            if token.type in _INTERPOLATED_STRING_END:
                string_depth -= 1
                if string_depth == 0:
                    previous = token
                    previous_is_attribute_name = False
            continue
        if token.type == tokenize.OP and token.string == ".":
            # An attribute NAME is never translated, so the keyword meaning of
            # its spelling must not decide whether the next dot is an attribute
            # dot: ``obj.<local-from>.<local-if>`` stays an attribute chain.
            attribute_dot = previous is not None and (
                previous_is_attribute_name or _ends_expression(previous, reverse)
            )
        after_dot = (
            previous is not None
            and previous.type == tokenize.OP
            and previous.string == "."
        )
        replacement_word = (
            reverse.get(token.string)
            or reverse.get(unicodedata.normalize("NFKC", token.string))
            or reverse.get(unicodedata.normalize("NFD", token.string))
        )
        if (
            token.type == tokenize.NAME
            and not (after_dot and attribute_dot)
            and replacement_word is not None
        ):
            row, column = token.start
            replacements.setdefault(row, []).append(
                (column, token.end[1], replacement_word)
            )
        if token.type in _SIGNIFICANT:
            previous = token
            previous_is_attribute_name = (
                token.type == tokenize.NAME and after_dot and attribute_dot
            )

    out_lines: list[str] = []
    column_maps: list[tuple[int, ...]] = []
    for lineno, line in enumerate(normalized.split("\n"), 1):
        edits = sorted(replacements.get(lineno, ()))
        if not edits:
            out_lines.append(line)
            column_maps.append(())
            continue
        parts: list[str] = []
        column_map: list[int] = []
        position = 0
        for start, end, replacement in edits:
            parts.append(line[position:start])
            column_map.extend(range(position, start))
            parts.append(replacement)
            # Spread replacement columns proportionally across the
            # original token span: end-of-token error offsets then map
            # near the token end instead of collapsing to its start.
            span = end - start
            for i in range(len(replacement)):
                column_map.append(start + min(span, i * span // len(replacement)))
            position = end
        parts.append(line[position:])
        column_map.extend(range(position, len(line)))
        out_lines.append("".join(parts))
        column_maps.append(tuple(column_map))

    # split("\n") leaves a phantom final segment for trailing-newline
    # sources; dropping its empty map keeps original_column clamping
    # identical with and without the trailing newline.
    if normalized.endswith("\n") and column_maps and column_maps[-1] == ():
        column_maps.pop()

    return Translation(
        original=original,
        python="\n".join(out_lines),
        column_maps=tuple(column_maps),
    )
