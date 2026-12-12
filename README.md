# polyglot-python

[![npm version](https://img.shields.io/npm/v/polyglot-python.svg)](https://www.npmjs.com/package/polyglot-python)
[![PyPI](https://img.shields.io/pypi/v/polyglot-python.svg)](https://pypi.org/project/polyglot-python/)

Write Python in your own language, deterministically.

Current release: **0.2.3**, published to PyPI and npm.

polyglot-python is a keyword transpiler for Python. You keep Python's grammar and write
programs with localized keywords; polyglot-python maps those keywords to the real Python
keywords and hands the result to CPython. No AI, no network, no randomness:
the same source, locale and version always produce byte-identical Python.

It is not a prose-to-code translator and it does not guess intent. It is Python
syntax with your words.

## Install

```bash
pip install polyglot-python
pip install -e .              # from source
```

Requires Python 3.12+. Python 3.10/3.11 are not supported because
their tokenizer splits Indic combining marks, so several Hindi keywords would
not translate. No runtime dependencies.

Node.js users can install the thin npm wrapper (Node.js 18 or newer). It forwards every command to
the Python CLI, so the Python package must be installed as well.

```bash
npm install -g polyglot-python
```

## Quick start

`examples/classify.tr`:

```python
fonksiyon classify(n):
    eğer n % 15 == 0:
        döndür "FizzBuzz"
    değilse_eğer n % 3 == 0:
        döndür "Fizz"
    değilse_eğer n % 5 == 0:
        döndür "Buzz"
    değilse:
        döndür str(n)

için n içinde range(1, 16):
    print(classify(n))
```

```bash
polyglot-python run examples/classify.tr
polyglot-python check examples/classify.tr
polyglot-python translate examples/classify.tr
polyglot-python translate examples/classify.tr -o classify.py
```

The same FizzBuzz program is included for every locale under `examples/`.

A broader `examples/tour.<code>` program exercises all 35 keywords — classes,
exceptions, generators, closures, `with` and `async`/`await` — and prints the
same result in every locale:

```bash
polyglot-python run examples/tour.tr
```

## Locales

| Code | Language   | `if`     | `def`       | `return`  |
|------|------------|----------|-------------|-----------|
| tr   | Türkçe     | `eğer`   | `fonksiyon` | `döndür`  |
| es   | Español    | `si`     | `función`   | `devolver`|
| pt   | Português  | `se`     | `função`    | `retornar`|
| de   | Deutsch    | `wenn`   | `funktion`  | `zurückgeben` |
| fr   | Français   | `si`     | `fonction`  | `retourner` |
| zh   | 中文        | `如果`   | `函数`      | `返回`    |
| hi   | हिन्दी      | `अगर`    | `फलन`       | `लौटाओ`   |
| ar   | العربية    | `إذا`    | `دالة`      | `إرجاع`   |
| ru   | Русский    | `если`   | `определить`| `вернуть` |
| it   | Italiano   | `se`     | `funzione`  | `restituisci` |
| nl   | Nederlands | `indien` | `functie`   | `retourneer` |
| pl   | Polski     | `jeśli`  | `funkcja`   | `zwróć`   |
| id   | Bahasa Indonesia | `jika` | `fungsi` | `kembalikan` |
| vi   | Tiếng Việt | `nếu`    | `hàm`       | `trả_về`  |
| ja   | 日本語      | `もし`   | `関数`      | `返す`    |
| ko   | 한국어      | `만약`   | `함수`      | `반환`    |
| uk   | Українська | `якщо`  | `функція`   | `повернути` |
| ro   | Română     | `dacă`  | `funcție`   | `returnează` |
| sv   | Svenska    | `om`    | `funktion`  | `returnera` |
| el   | Ελληνικά   | `αν`    | `συνάρτηση` | `επιστροφή` |

`polyglot-python locales` prints the full list, and `polyglot-python keywords tr`
prints one locale's complete Python-to-localized mapping. Every locale defines
exactly the 35 Python hard keywords (`keyword.kwlist`); soft keywords such as
`match`, `case`, `type` and 3.15's `lazy` stay English.

Locale selection order for a directly named file:

1. `--lang CODE`
2. directive on one of the first two lines after an optional shebang (a
   coding-cookie line may precede it; scanning stops at the first
   non-comment line, so a blank line before the directive ends the search):
   `# polyglot-python: tr`
3. file suffix: `.tr`, `.es`, `.pt`, `.de`, `.fr`, `.zh`, `.hi`, `.ar`, `.ru`,
   `.it`, `.nl`, `.pl`, `.id`, `.vi`, `.ja`, `.ko`, `.uk`, `.ro`, `.sv`, `.el`

For files collected by scanning a directory, each file's own directive or
suffix wins over `--lang`, so mixed-locale trees check correctly.

## CLI

```text
polyglot-python run [--lang CODE] FILE [args...]
polyglot-python check [--lang CODE] PATH [PATH ...]
polyglot-python translate FILE [--lang CODE] [-o OUT | --output OUT]
polyglot-python locales
polyglot-python keywords CODE
polyglot-python --version
```

`--lang` must come before the paths for `check` (argparse rejects it after
the first path); for `run`, everything after `FILE` belongs to the program.

Invoke the installed `polyglot-python` console script rather than
`python -m polyglot_python`: CPython resolves `-m` against the current working
directory before any package code runs, so a `polyglot_python.py` file or a
`polyglot_python/` directory that happens to sit next to your shell would be
imported instead of the installed package. The bundled npm wrapper passes
Python's `-P` flag for the same reason, so the `python -m polyglot_python` it
spawns cannot be shadowed by the working directory.

For `run`, place options before `FILE`; everything after `FILE` is passed to the
program as `sys.argv[1:]`, except that a single `--` placed immediately after
`FILE` is consumed by argument parsing (repeat it if the program needs one). The
program executes the way `python FILE` would:
the script's directory is placed first on `sys.path`, so sibling modules import
normally, and the program is registered as the `__main__` module. The working
directory itself is never importable while the program runs, so a module that
happens to sit next to your shell cannot shadow the installed package.

## Guarantees

- Only exact `NAME` tokens that match a locale keyword are rewritten. Strings,
  comments, f-strings, numbers, identifiers and attribute names are untouched.
- Line numbers are preserved one-to-one; a per-line column map translates
  reported error positions back to the localized source.
- `translate -o` and stdout output are UTF-8 with LF line endings on every
  platform, so exports are byte-identical and re-verifiable.
- `check` translates and compiles without executing the programs, so localized
  sources can be validated safely; it accepts several paths and exits nonzero
  if any of them fails. A directory is searched recursively for files whose
  suffix names a locale, skipping hidden files and directories.
- A localized keyword after an attribute dot is treated as an attribute name
  and never rewritten; the dots of a relative import (`dan . içe_aktar`) do not
  suppress translation.
- Localized keywords are reserved words in their locale.
- Missing files, invalid UTF-8, unknown locales and untokenizable input fail
  with a clear message; nothing is guessed or silently skipped.
- Error headers are localized; CPython's detail text (for example
  `ZeroDivisionError`) remains English for now.
- Exit codes from the executed program are propagated.
- `run` matches CPython's script behavior: the script's directory leads
  `sys.path` (so local imports work) and the program is the `__main__` module.
  Every `sys.path` entry that resolves to the working directory is removed for
  the duration of the run, so a module in the user's directory cannot shadow
  the installed package or the standard library.
- That module carries CPython's metadata (`__loader__`, `__cached__` while the
  interpreter still defines it, `__builtins__`), and runtime tracebacks show
  only the program's own frames, never the translator's internals.
- A downstream pipe that closes early (`translate FILE | head`) exits quietly
  with status 1 instead of printing a traceback.

## Limits

- Phase 1 localizes keywords only: no localization of builtins (`print`,
  `range`, ...), the standard library, or English exception text.
- This is not a natural-language compiler. It does not understand Spanish or
  Turkish prose; it understands Python syntax written with localized keywords.
- The release ships 20 locales. Other languages can be added by editing
  `src/polyglot_python/locales.json` (plus a `_SUFFIX_LOCALES` entry in
  `translator.py` for suffix-based discovery); malformed tables are rejected
  at load time.
- Tested on CPython 3.12 on Windows; CI covers 3.12-3.15 on Linux and 3.12
  on Windows and macOS. The code targets 3.12+.

## Development

```bash
python -m venv .venv
.venv/Scripts/pip install -e ".[dev]"
.venv/Scripts/python -m pytest -q --cov=polyglot_python --cov-fail-under=100
.venv/Scripts/python -m ruff check src tests
.venv/Scripts/python -m mypy src
```

The commands above use Windows venv paths (`.venv/Scripts/...`); on
Linux/macOS use `.venv/bin/...` instead.

The suite contains 386 tests with 100% statement and branch coverage
(524 statements, 152 branches, no partial branches, on CPython 3.12), including every
keyword in both directions for all 20 locales, end-to-end CLI runs of every
example, version consistency with the changelog and the npm wrapper, and
byte-level determinism checks. CI runs `ruff check src tests` and `mypy src`
as a `lint` job, then Ubuntu 3.12-3.15 plus Windows and macOS
at 3.12, enforces the 100% coverage gate on Linux 3.12, translates every
example twice on all three operating systems to compare bytes and line counts,
builds the wheel, installs it into a clean environment, checks every example
with it and runs one end to end, and runs the npm wrapper against the installed
Python package. CodeQL scans the Python sources on pushes and pull requests
to `main`, and weekly. Dependabot is configured for pip and GitHub Actions, but both
entries set `open-pull-requests-limit: 0`, so it opens no version-update pull
requests. Separate release workflows publish tagged GitHub Releases to PyPI and
npm through Trusted Publishing.

## Releasing

Publishing uses Trusted Publishing for both registries and stores no API token.

1. Configure the trusted publishers once:
   - PyPI: publisher for project `polyglot-python`: owner `Furox-Art`,
     repository `polyglot-python`, workflow `release.yml`, environment `pypi`.
   - npm: trusted publisher for package `polyglot-python`: owner `Furox-Art`,
     repository `polyglot-python`, workflow `release-npm.yml`, environment
     `npm`.
2. Change `version` in `pyproject.toml`,
   `src/polyglot_python/__init__.py`, `npm/package.json` and `CITATION.cff`
   together; the test suite rejects drift.
3. Publish a GitHub Release with tag `v<version>`. `release.yml` verifies the
   tag, builds the sdist and wheel, and uploads them to PyPI; `release-npm.yml`
   (also runnable via `workflow_dispatch`, with the tag check running on every
   trigger) verifies the same version and publishes `npm/` to npm with provenance.

## License

[MIT](LICENSE)
