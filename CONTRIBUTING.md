# Contributing to Commitron

Thanks for taking the time to contribute. This document covers the local setup, the checks a change must pass, and the conventions this project follows.

By participating you agree to the [Code of Conduct](CODE_OF_CONDUCT.md). For security issues, follow [SECURITY.md](SECURITY.md) instead of opening a public issue.

## Ways to contribute

- **Report a bug** — use the bug report template and include `commitron doctor` output plus the exact command you ran.
- **Request a feature** — use the feature request template. Describe the problem before the solution.
- **Improve docs** — README corrections, clearer troubleshooting steps, and provider notes are all welcome.
- **Send code** — bug fixes, tests, and small focused features. Open an issue first for anything larger than a fix.

## Development setup

Commitron needs Python 3.11+ and Git on `PATH`.

```bash
git clone https://github.com/Error404-uv/commitron.git
cd commitron
python -m pip install -e ".[test]"
```

Optional extras:

```bash
python -m pip install -e ".[test,secure-store]"   # adds keyring for OS credential tests
```

Verify the setup:

```bash
python -m commitron --version
python -m commitron doctor
```

## Project layout

```
src/commitron/
  cli.py           argument parsing and command handlers
  ai.py            prompt construction, chunking, response validation
  providers.py     provider registry and HTTP adapters
  git_ops.py       all Git subprocess calls (argument arrays, never a shell)
  config.py        per-user config, profiles, project conventions
  credentials.py   environment and OS keychain credential lookup
  safety.py        local secret-pattern heuristics
tests/             pytest suite, one module per source module
```

Two rules shape the design:

1. **No shell.** Every Git and HTTP call takes an argument array or explicit headers. Never introduce `shell=True` or string interpolation into a command line.
2. **No silent mutation.** Commitron never stages files the user did not select, never pushes, never resets, and never rewrites history.

## Running the checks

CI runs these on Windows, macOS, and Linux across Python 3.11–3.15. Run the same set locally before opening a pull request.

```bash
ruff check src tests                 # lint
pytest                               # tests
coverage run -m pytest && coverage report --fail-under=80
python -m build                      # wheel + sdist
twine check --strict dist/*          # metadata validation
```

All of these must pass. Do not lower the coverage threshold to make a build green.

## Writing tests

- Tests are offline. Provider HTTP calls are mocked; the suite never needs an API key or network access.
- Use `monkeypatch` to set config and environment. Never write to the real user config directory.
- Cover the failure path, not just the happy path: malformed responses, missing credentials, oversized input, and cancellation.
- Platform-sensitive behaviour belongs in a dedicated test. Anything touching paths, file names, or subprocesses must pass on Windows, macOS, and Linux.

## Commit messages

This project uses [Conventional Commits](https://www.conventionalcommits.org/):

```
feat: add OpenRouter provider
fix(cli): validate --count before the diff is read
docs: clarify Ollama setup
test: cover retry backoff on 429
```

Rules:

- Subject under 72 characters, imperative mood, lowercase after the type prefix.
- One logical change per commit. If a commit needs "and" to describe it, split it.
- Reference the issue in the body when one exists.

Conveniently, Commitron can write these for you:

```bash
git add src/commitron/providers.py
commitron commit
```

## Pull requests

- Keep the diff focused. Unrelated refactors belong in a separate PR.
- Fill in the pull request template, including the safety checklist.
- Add a CHANGELOG entry under an `Unreleased` heading for user-facing changes.
- Expect review comments about the safety guarantees above; they are the project's most important invariant.

## Release process (maintainers)

1. Update `CHANGELOG.md` and the `## What's new` section of the README.
2. Bump the version in `src/commitron/__init__.py` and `pyproject.toml` together.
3. Run the full check set above.
4. `python -m build`, then `twine upload dist/*`.
5. Tag the commit and attach the wheel, sdist, and `SHA256SUMS.txt` to a GitHub release.

## Questions

Open a discussion or an issue. Include your OS, Python version, and `commitron --version`.
