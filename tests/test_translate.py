import io
from contextlib import redirect_stdout

import pytest

from polyglot_python import TokenizeFailure, load_locales, translate

LOCALES = load_locales()
TR = LOCALES["tr"]


def test_keywords_translated_lines_preserved():
    source = "eğer Doğru:\n    geç\ndeğilse:\n    yükselt Hata()\n"
    result = translate(source, TR)
    assert result.python == "if True:\n    pass\nelse:\n    raise Hata()\n"
    assert len(result.python.split("\n")) == len(source.split("\n"))


def test_operators_and_constants():
    source = "eğer değil (a == 1 ve b == 2):\n    geç\n"
    assert translate(source, TR).python == (
        "if not (a == 1 and b == 2):\n    pass\n"
    )


def test_strings_comments_fstrings_untouched():
    source = 'print("eğer")  # değilse\nprint(f"iken {1}")\n'
    assert translate(source, TR).python == source


def test_fstring_keeps_debug_name_and_nested_interpolation():
    source = (
        'globals()["Doğru"] = 42\n'
        'eğer Doğru:\n'
        '    print(f"{Doğru=} {f\'{Doğru}\'}")\n'
    )
    translated = translate(source, TR)
    assert translated.python == source.replace("eğer Doğru:", "if True:")
    output = io.StringIO()
    with redirect_stdout(output):
        exec(compile(translated.python, "<memory>", "exec"), {})
    assert output.getvalue() == "Doğru=42 42\n"


def test_template_string_keeps_interpolation():
    source = 't"{Doğru=} {f\'{Doğru}\'}"\n'
    assert translate(source, TR).python == source


def test_identifier_substrings_untouched():
    source = "eğerlik = 1\ndeğilseki = 2\n"
    assert translate(source, TR).python == source


def test_attribute_names_untouched():
    source = "nesne.eğer = 1\n"
    assert translate(source, TR).python == source


def test_attribute_after_expression_untouched():
    source = (
        'a = Doğru.eğer\n'
        'b = (x).eğer\n'
        'c = 1 .eğer\n'
        'd = "metin".eğer\n'
        'e = f"{x}".eğer\n'
    )
    assert translate(source, TR).python == source.replace("Doğru", "True")


def test_attribute_chain_after_localized_from_is_untouched():
    source = "nesne.dan.eğer\n"
    assert translate(source, TR).python == source


@pytest.mark.parametrize("code", sorted(LOCALES))
def test_attribute_chain_after_localized_from_is_untouched_in_every_locale(code):
    locale = LOCALES[code]
    words = locale.keywords
    for source in (
        f"obj.{words['from']}.{words['if']}\n",
        f"obj.{words['from']}\n",
        f"a.{words['from']}.{words['if']}.b\n",
    ):
        assert translate(source, locale).python == source


def test_attribute_chain_inside_strings_comments_and_fstrings_untouched():
    source = (
        'print("nesne.dan.eğer")  # nesne.dan.eğer\n'
        'x = f"{nesne.dan.eğer}"\n'
        'y = f"{nesne.dan}.{nesne.eğer}"\n'
    )
    assert translate(source, TR).python == source


def test_relative_import_keywords_are_translated():
    source = "dan . içe_aktar os\ndan .. içe_aktar yardımcı\ndan ... içe_aktar derin\n"
    assert translate(source, TR).python == (
        "from . import os\nfrom .. import yardımcı\nfrom ... import derin\n"
    )
    assert translate("from . içe_aktar os\n", TR).python == "from . import os\n"


@pytest.mark.parametrize("code", sorted(LOCALES))
def test_relative_import_after_dot_is_translated_in_every_locale(code):
    locale = LOCALES[code]
    words = locale.keywords
    source = (
        f"{words['from']} . {words['import']} os\n"
        f"{words['from']} .. {words['import']} util\n"
    )
    assert translate(source, locale).python == (
        "from . import os\nfrom .. import util\n"
    )


@pytest.mark.parametrize("code", sorted(LOCALES))
def test_every_relative_import_level_is_translated_in_every_locale(code):
    locale = LOCALES[code]
    words = locale.keywords
    source = (
        f"{words['from']} . {words['import']} os\n"
        f"{words['from']} .. {words['import']} util\n"
        f"{words['from']} ... {words['import']} deep\n"
    )
    assert translate(source, locale).python == (
        "from . import os\nfrom .. import util\nfrom ... import deep\n"
    )


def test_crlf_normalized():
    source = "eğer Doğru:\r\n    geç\r\n"
    assert translate(source, TR).python == "if True:\n    pass\n"


def test_no_locale_is_identity():
    source = "print(1)\r\nif True:\r\n    pass\r\n"
    result = translate(source, None)
    assert result.python == "print(1)\nif True:\n    pass\n"
    assert result.column_maps == ((), (), (), ())
    assert result.original_column(2, 5) == 5


def test_original_column_maps_across_replacement():
    source = "eğer Doğru:\n    geç\n"
    result = translate(source, TR)
    assert result.python == "if True:\n    pass\n"
    # Replacement columns spread proportionally across the original
    # token span (was: all mapped to the token start).
    assert result.original_column(1, 4) == 6
    assert result.original_column(1, 2) == 3
    assert result.original_column(2, 5) == 5
    assert result.original_column(99, 5) == 5
    assert result.original_column(0, 7) == 7


def test_column_maps_align_with_output_lines():
    source = "eğer a ve b:\n    döndür a\n"
    result = translate(source, TR)
    assert result.python.split("\n")[0] == "if a and b:"
    for line, column_map in zip(
        result.python.splitlines(), result.column_maps, strict=True
    ):
        assert not column_map or len(column_map) == len(line)


def test_leading_bom_is_dropped():
    source = "\ufeffeğer Doğru:\n    geç\n"
    result = translate(source, TR)
    assert result.python == "if True:\n    pass\n"
    assert result.original == "eğer Doğru:\n    geç\n"
    assert not result.python.startswith("\ufeff")
    assert not result.original.startswith("\ufeff")
    compile(result.python, "<memory>", "exec")


def test_leading_bom_is_dropped_without_a_locale():
    result = translate("\ufeffprint(1)\r\n", None)
    assert result.python == "print(1)\n"
    assert result.original == "print(1)\r\n"


def test_unterminated_string_fails_closed():
    with pytest.raises(TokenizeFailure) as caught:
        translate('metin = """açık\n', TR)
    assert caught.value.line == 1
    assert caught.value.column == 10
    assert caught.value.detail == "EOF in multi-line string"


def test_indentation_error_fails_closed():
    with pytest.raises(TokenizeFailure) as caught:
        translate("eğer Doğru:\n    geç\n  geç\n", TR)
    assert caught.value.line == 3
    assert caught.value.column == 6
    assert caught.value.detail.startswith("unindent does not match")


@pytest.mark.parametrize("code", sorted(LOCALES))
def test_every_locale_executes(code):
    locale = LOCALES[code]
    words = locale.keywords
    source = (
        f"{words['def']} hedef(deger):\n"
        f"    {words['if']} deger > 0:\n"
        f"        {words['return']} \"artı\"\n"
        f"    {words['else']}:\n"
        f"        {words['return']} \"eksi\"\n"
        "\nprint(hedef(5))\n"
    )
    first = translate(source, locale)
    assert translate(source, locale).python == first.python
    output = io.StringIO()
    with redirect_stdout(output):
        exec(compile(first.python, "<memory>", "exec"), {})
    assert output.getvalue().strip() == "artı"


@pytest.mark.parametrize("code", sorted(LOCALES))
def test_every_keyword_translates_both_directions(code):
    locale = LOCALES[code]
    for python_word, local_word in locale.keywords.items():
        assert translate(f"{local_word}\n", locale).python == f"{python_word}\n"
        assert translate(f"{python_word}\n", locale).python == f"{python_word}\n"


@pytest.mark.parametrize("code", sorted(LOCALES))
def test_attribute_names_untouched_in_every_locale(code):
    locale = LOCALES[code]
    source = f"value.{locale.keywords['if']} = 1\n"
    assert translate(source, locale).python == source
