import keyword

import pytest

from polyglot_python import has_locale_suffix, load_locales, resolve_locale

EXPECTED_CODES = {
    "tr",
    "es",
    "pt",
    "de",
    "fr",
    "zh",
    "hi",
    "ar",
    "ru",
    "it",
    "nl",
    "pl",
    "id",
    "vi",
    "ja",
    "ko",
    "uk",
    "ro",
    "sv",
    "el",
}


def test_all_locales_present_and_complete():
    locales = load_locales()
    assert set(locales) == EXPECTED_CODES
    for code, locale in locales.items():
        assert locale.code == code
        assert locale.name
        assert set(locale.keywords) == set(keyword.kwlist)
        assert len(locale.keywords) == 35
        values = list(locale.keywords.values())
        assert len(set(values)) == len(values)
        assert all(value.isidentifier() for value in values)
        assert set(locale.messages) == {
            "syntax_error",
            "runtime_error",
            "token_error",
        }
    # Non-Turkish names/messages are pinned exactly (not merely truthy):
    # a validator-legal "X" everywhere must fail here.
    assert locales["de"].name == "Deutsch"
    assert locales["es"].name == "Español"
    assert locales["de"].messages["syntax_error"] == "Syntaxfehler"
    assert locales["de"].messages["token_error"] == "Tokenisierungsfehler"
    assert locales["es"].messages["syntax_error"] == "Error de sintaxis"


def test_reverse_keywords_roundtrip():
    for locale in load_locales().values():
        reverse = locale.reverse_keywords
        # Reverse map also carries NFD/NFKC aliases of each local word
        # (CPython folds identifiers), so it may be larger than keywords.
        assert set(locale.keywords.values()) <= set(reverse)
        for python_word, local_word in locale.keywords.items():
            assert reverse[local_word] == python_word


@pytest.mark.parametrize(
    ("code", "python_word", "local_word"),
    [
        ("tr", "if", "eğer"),
        ("es", "def", "función"),
        ("pt", "else", "senão"),
        ("de", "while", "solange"),
        ("fr", "return", "retourner"),
        ("zh", "class", "类"),
        ("hi", "return", "लौटाओ"),
        ("ar", "import", "استورد"),
        ("ru", "if", "если"),
        ("it", "if", "se"),
        ("nl", "if", "indien"),
        ("pl", "while", "dopóki"),
        ("id", "return", "kembalikan"),
        ("vi", "import", "nhập"),
        ("ja", "class", "クラス"),
        ("ko", "if", "만약"),
        ("uk", "while", "поки"),
        ("ro", "return", "returnează"),
        ("sv", "class", "klass"),
        ("el", "import", "εισαγωγή"),
    ],
)
def test_known_mappings(code, python_word, local_word):
    assert load_locales()[code].keywords[python_word] == local_word


def test_resolve_explicit_wins():
    assert resolve_locale("ES", "# polyglot-python: tr\n", "x.fr") == "es"


def test_resolve_directive():
    assert resolve_locale(None, "# polyglot-python: zh\nprint(1)\n") == "zh"


def test_resolve_suffix():
    assert resolve_locale(None, "print(1)\n", "program.DE") == "de"


@pytest.mark.parametrize("code", sorted(EXPECTED_CODES))
def test_every_locale_resolves_by_suffix(code):
    assert resolve_locale(None, "print(1)\n", f"program.{code}") == code


@pytest.mark.parametrize("code", sorted(EXPECTED_CODES))
def test_localized_from_and_if_are_usable_as_attribute_names(code):
    keywords = load_locales()[code].keywords
    local_from = keywords["from"]
    local_if = keywords["if"]
    for word in (local_from, local_if):
        assert word.isidentifier()
        assert not keyword.iskeyword(word)
    assert local_from != local_if


def test_resolve_none():
    assert resolve_locale(None, "print(1)\n", "program.py") is None
    assert resolve_locale(None, "print(1)\n") is None


def test_resolve_directive_must_be_first_line():
    assert resolve_locale(None, "x = 1\n# polyglot-python: tr\n") is None


def test_resolve_directive_after_shebang():
    text = "#!/usr/bin/env polyglot-python run\n# polyglot-python: tr\nprint(1)\n"
    assert resolve_locale(None, text) == "tr"


def test_resolve_directive_must_follow_shebang_directly():
    text = "#!/usr/bin/env polyglot-python run\n\n# polyglot-python: tr\n"
    assert resolve_locale(None, text) is None


def test_resolve_directive_after_bom():
    assert resolve_locale(None, "\ufeff# polyglot-python: tr\nprint(1)\n") == "tr"


def test_resolve_directive_after_bom_and_shebang():
    text = "\ufeff#!/usr/bin/env polyglot-python run\n# polyglot-python: tr\n"
    assert resolve_locale(None, text) == "tr"


def test_resolve_explicit_with_bom():
    assert resolve_locale("\ufeffTR", "print(1)\n") == "tr"
    assert resolve_locale(" \ufeffTR ", "print(1)\n") == "tr"


def test_has_locale_suffix():
    assert has_locale_suffix("program.TR")
    assert has_locale_suffix("a/b/tour.ja")
    assert not has_locale_suffix("program.py")
    assert not has_locale_suffix("program")
