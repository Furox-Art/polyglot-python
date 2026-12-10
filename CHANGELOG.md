# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed

- Ellipsis attributes are no longer mistaken for keyword tokens, an
  empty `--lang` is an unknown-locale error instead of a silent
  fallback, and locale-less tokenization no longer crashes.

### Changed

- Docs site publishing workflow; CLI syntax order and CITATION
  version-lockstep corrections.

## [0.2.3] - 2026-12-05

### Added

- The `# polyglot-python: xx` directive may also sit on the line after a
  shebang, so executable localized scripts can declare their locale without
  passing `--lang`.
- A `lint` CI job that runs `ruff check` and `mypy`, so the tree is gated on
  static analysis and not only on tests.
- A CodeQL workflow that scans the Python sources on push, pull request and a
  weekly schedule.

### Changed

- Version bump in `pyproject.toml`, `npm/package.json`,
  `src/polyglot_python/__init__.py` and `CITATION.cff` so both registries
  republish the package record. The other entries in this section were pending
  under `[Unreleased]` and ship in this release.
- The coverage gate now measures branches as well as statements
  (`[tool.coverage.run] branch = true`). The suite already satisfied it:
  430 statements, 114 branches, no partial branches on CPython 3.12-3.15.

### Fixed

- Relative imports such as `dan . içe_aktar` now translate: a localized
  keyword that follows a relative-import dot was treated as an attribute name
  and left in English, so `check` and `run` rejected the file.
- Syntax error columns reported by `check` and `run` now match non-ASCII
  localized lines; `compile` was reading the error line from the localized
  file and shifting the offset on lines with multibyte text.
- `run` no longer leaves the working directory on `sys.path` while the program
  executes. `python -m polyglot_python run FILE` puts the working directory
  first on `sys.path`, so a module sitting in the user's directory (for
  example `polyglot_python.py`) could shadow the installed package or the
  standard library inside the program.
- `translate()` and `resolve_locale()` now drop a leading U+FEFF byte order
  mark. A BOM that survived decoding used to reach `Translation.python` and
  `Translation.original` (where `compile` rejects it as an invalid
  non-printable character) and hid a `# polyglot-python: xx` directive or a
  shebang from the locale resolver.
- The `Release npm` workflow now verifies the release tag on a manual
  `workflow_dispatch` run as well; the assertion was gated on
  `GITHUB_EVENT_NAME == "release"`, so a manual run published to npm with the
  tag check skipped.

## [0.2.2] - 2026-11-23

- Keep direct-script metadata consistent with CPython 3.12–3.15 while satisfying the coverage gate on every tested interpreter.

### Added

- Six locales: Italian (`it`), Dutch (`nl`), Polish (`pl`), Indonesian (`id`),
  Vietnamese (`vi`) and Japanese (`ja`), each with an `examples/classify.<code>`
  program.
- A broader `examples/tour.<code>` program per locale that exercises all 35
  keywords (classes, exceptions, generators, closures, `with`,
  `async`/`await`) and is verified to translate back to a reference program.
- `polyglot-python keywords CODE` prints a locale's complete
  Python-to-localized keyword table.
- Five locales: Korean (`ko`), Ukrainian (`uk`), Romanian (`ro`), Swedish (`sv`)
  and Greek (`el`), each with `classify` and `tour` example programs.
- `check` accepts several files in one invocation and exits nonzero if any of
  them fails, so a whole set of localized sources can be validated in CI.
- `check` also accepts directories, which are searched recursively for files
  whose suffix names a locale, skipping hidden entries.
- `has_locale_suffix(path)` is exported for callers that need to recognize
  localized file names.
- Python 3.15 coverage: the CI matrix and package classifiers include 3.15,
  where PEP 810's soft keyword `lazy` stays English like `match`, `case` and
  `type`.

### Fixed

- The mkdocs site description still advertised the original 8 locales from
  v0.1.0; it now states the 20 shipped locales. Metadata tests pin the site
  description and the README locale table to `locales.json` so documentation
  cannot drift from the shipped locale set again.
- `run` now executes a program the way `python FILE` does: the script's
  directory leads `sys.path`, so sibling imports work, and the program is
  registered as the `__main__` module.
- `run` no longer leaks the translator's internal frame into runtime
  tracebacks, and the executed module carries CPython's `__loader__`,
  `__builtins__` and, before Python 3.15, `__cached__`, so programs that
  inspect themselves see the same values as under `python FILE`.
- A downstream pipe that closes early (for example `translate FILE | head`) no
  longer prints a traceback; the command exits quietly with status 1.

## [0.2.1] - 2026-11-01

### Added

- npm release workflow using Trusted Publishing.

## [0.2.0] - 2026-10-31

### Added

- `polyglot-python check FILE [--lang CODE]` translates and compiles without
  executing, with localized syntax errors.
- Russian (`ru`) locale, including `examples/classify.ru`.
- Release workflow using PyPI Trusted Publishing.
- npm wrapper package that forwards to the Python CLI.

### Changed

- Tests cover every keyword in both directions for all 9 locales, every example
  through the CLI, and version consistency with the changelog.
- CI tests Python 3.12-3.14 on Linux and 3.12 on Windows and macOS, cancels
  superseded runs, enforces job timeouts, and smoke-tests the built wheel in a
  clean environment.
- Dependabot updates pip dependencies and GitHub Actions weekly.
- Package metadata uses PEP 639 license expressions.

## [0.1.0] - 2026-10-31

### Added

- Initial deterministic keyword transpiler with 8 locales: tr, es, pt, de, fr,
  zh, hi, ar. Phase 1 prototype, not published to PyPI.

[Unreleased]: https://github.com/Furox-Art/polyglot-python/compare/v0.2.3...HEAD
[0.2.3]: https://github.com/Furox-Art/polyglot-python/releases/tag/v0.2.3
[0.2.2]: https://github.com/Furox-Art/polyglot-python/releases/tag/v0.2.2
[0.2.1]: https://github.com/Furox-Art/polyglot-python/releases/tag/v0.2.1
[0.2.0]: https://github.com/Furox-Art/polyglot-python/releases/tag/v0.2.0
