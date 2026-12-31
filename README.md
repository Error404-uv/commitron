<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.svg">
  <img src="docs/assets/logo-light.svg" width="110" alt="Commitron">
</picture>

# ⚡ Commitron

### A safer, multi-provider AI Git assistant for your terminal

[![CI](https://github.com/Error404-uv/commitron/actions/workflows/ci.yml/badge.svg)](https://github.com/Error404-uv/commitron/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/commitron?color=blue&logo=pypi&logoColor=white)](https://pypi.org/project/commitron/)
[![Downloads](https://img.shields.io/pypi/dm/commitron?color=blue)](https://pypi.org/project/commitron/)
[![Python](https://img.shields.io/pypi/pyversions/commitron?logo=python&logoColor=white)](https://pypi.org/project/commitron/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

<sub>Windows · macOS · Linux (Ubuntu, Debian, Fedora, Arch, Kali, Parrot OS)</sub>

[**Getting started**](docs/getting-started.md) ·
[**Providers**](docs/providers.md) ·
[**CLI reference**](docs/cli-reference.md) ·
[**Safety model**](docs/safety.md) ·
[**Examples**](examples/) ·
[**Troubleshooting**](docs/troubleshooting.md)

</div>

![Commitron generating three commit messages for a staged change, then creating the selected commit](docs/assets/demo.gif)

Commitron assists with everyday Git workflows and uses an AI provider you choose to draft commit messages or explain changes. It works from staged or unstaged diffs; it can stage only paths you explicitly select with `commitron stage`, and it never silently stages files. It does not push, pull, reset, stash, or rewrite history.

```bash
pip install commitron           # Python 3.11+
export GEMINI_API_KEY="..."     # or openai, anthropic, groq, deepseek, openrouter, ollama
commitron doctor                # verify Git, config, credentials, network
commitron models                # see every model your key unlocks
commitron hook install          # optional: let plain `git commit` fill the message
```

Without the hook, run `commitron commit` after staging. With it, `git commit` opens
with a message already written — you still read and save it yourself.



## What's new in 1.0.0rc10

- **No key-shaped literals anywhere in the tree.** The detector tests used to keep
  token-shaped strings in the source; they are assembled at run time now. A fixture
  only needs the shape, and a key-shaped string in a repository is indistinguishable
  from a leak to a reviewer or a scanner.
- **Hunk-level splitting.** `commitron split --hunks` groups individual hunks, so one
  file holding two unrelated changes becomes two commits. `--apply` stages each group
  and commits it in order, after showing the plan and asking once. Every file is
  rebuilt from its hunks and compared **by object id** with the staged blob before
  anything moves, so wrong hunk arithmetic or an encoding mismatch fails loudly.
- **`--verbose` shows what a request sends and costs** — input tokens, the response
  budget, and a cost estimate once you supply your own prices.
- **A live provider workflow** calls the real API on demand and weekly, because the
  mocked suite cannot see a retired model or a rejected request field.
- **`commitron hook install`** puts Commitron inside `git commit`.
- **`commitron models`** lists every model your own API key can use.
- Anthropic was returning 404 for everyone: its default model had been retired
  upstream. Fixed, along with a request body current Claude models reject.

## Requirements

- Python 3.11 or newer (CI targets 3.11–3.15)
- Git available on `PATH`
- An API key for any hosted provider — Gemini, OpenAI, Anthropic, Groq, DeepSeek, or OpenRouter — or a running local Ollama server

Commitron works out of the box on Windows 10/11, macOS (Intel + Apple Silicon), and all mainstream Linux distributions — Ubuntu, Debian, Fedora, Arch, Kali, Parrot OS, Mint, etc. Because the wheel is `py3-none-any` (pure Python), there is no per-platform build; the same installed package runs on every OS.

## Install

Commitron ships a universal wheel (`py3-none-any`) — the same package works on Windows, Linux (Ubuntu, Debian, Fedora, Arch, Kali, Parrot, etc.), and macOS:

```bash
# Any Linux/macOS
python3 -m pip install commitron

# Windows PowerShell
python -m pip install commitron

# Windows Command Prompt
python -m pip install commitron
```

Need it for a project? Install from source:

```bash
git clone https://github.com/Error404-uv/commitron.git
cd commitron
pip install -e .
```

For development and tests:

```bash
python -m pip install -e ".[test]"
pytest
ruff check src tests
```

## AI providers

Commitron works with any AI provider you choose. Built-in providers (all configurable via `commitron config set provider <name>`):

- **Gemini** (Google) — env `GEMINI_API_KEY`, free tier (default; `gemini-2.5-flash`)
- **OpenAI** — env `OPENAI_API_KEY`, paid (`gpt-4.1-mini`)
- **Ollama** — no API key, local models (`ollama pull qwen2.5-coder:7b`)
- **Anthropic** — env `ANTHROPIC_API_KEY`, Claude 3 Haiku
- **Groq** — env `GROQ_API_KEY`, free tier, fast open-weight models
- **DeepSeek** — env `DEEPSEEK_API_KEY`, free tier, DeepSeek-Coder
- **OpenRouter** — env `OPENROUTER_API_KEY`, gateway to many models

Any of these can be set via environment variable, saved in the OS keychain (`commitron auth set <provider>`), or configured interactively with `commitron config wizard`. Ollama needs no API key.

## Configure a provider

```bash
commitron config set provider groq
commitron models                 # every model your own key can use
commitron models --set           # pick one from that list and save it
commitron config set model llama-3.3-70b-versatile
commitron config show
commitron config wizard          # interactive setup
```

The model list is live — it comes from the provider, for your credential, so
beta, regional, and subscription-only models appear without a Commitron release.
Any model ID works; nothing is restricted to a built-in catalogue.

Every provider, its default model, free tier, and key name lives in
[docs/providers.md](docs/providers.md). Nothing else is required to switch.

### API keys

Environment variables take precedence over the optional OS keychain.

| Provider | Variable |
| --- | --- |
| Gemini | `GEMINI_API_KEY` |
| OpenAI | `OPENAI_API_KEY` |
| Anthropic | `ANTHROPIC_API_KEY` |
| Groq | `GROQ_API_KEY` |
| DeepSeek | `DEEPSEEK_API_KEY` |
| OpenRouter | `OPENROUTER_API_KEY` |
| Ollama | none needed (local) |

```powershell
# Windows PowerShell
$env:GROQ_API_KEY = "your-key"
```

```bat
:: Windows Command Prompt
set GROQ_API_KEY=your-key
```

```bash
# macOS / Linux
export GROQ_API_KEY="your-key"
```

### Keys in the OS keychain

```bash
pip install "commitron[secure-store]"
commitron auth set groq          # prompts; input is not echoed
commitron auth status            # per-provider state, no secret shown
commitron auth delete groq
```

Plaintext and fallback keyring backends are refused. With no secure backend
available, use environment variables.

### Profiles and session overrides

```bash
commitron config profile save work
commitron config profile list
commitron config profile use work
commitron config profile delete work
```

Config lives at `%APPDATA%\commitron` on Windows,
`~/Library/Application Support/commitron` on macOS, and
`$XDG_CONFIG_HOME/commitron` (default `~/.config/commitron`) on Linux. Print the
exact path with `commitron config path`.

One-session overrides: `COMMITRON_PROVIDER`, `COMMITRON_MODEL`,
`COMMITRON_BASE_URL`, and `COMMITRON_<PROVIDER>_MODEL` for any provider — for
example `COMMITRON_ANTHROPIC_MODEL` or `COMMITRON_OPENROUTER_MODEL`.

### Custom endpoints

Point `base_url` at an API root, for example
`https://your-gateway.example/v1`. Credentials in the URL are rejected and remote
plain-HTTP endpoints are refused, so a key is never sent unencrypted. Redirects
are not followed.

## Git workflows

Run commands inside a Git repository:

```bash
commitron status
commitron stage                 # interactively select exact paths to stage
commitron files                 # staged tracked files
commitron files --unstaged      # unstaged tracked files
commitron diff                  # staged diff
commitron diff --unstaged       # unstaged diff
commitron diff --stat           # staged summary
commitron history --limit 15
commitron history --analyze --limit 20
commitron branch
commitron branch create feature/my-change
commitron branch switch main
commitron branch suggest --description "Add OAuth login"
```

The AI branch suggestion sends the task description and current branch names to your configured AI provider after an explicit confirmation. Possible credential patterns trigger an additional warning. The suggested name is checked against Git's ref-format rules and existing branches; no branch is created automatically. Review the suggestion before creating it.

Suggest logical file-level commits from the current staged diff:

```bash
commitron split
commitron split --style gitmoji
```

`split` requires at least two staged tracked files. It groups whole files, not individual hunks within one file. Treat the output as a review aid: the grouping is AI-generated and may be wrong. Commitron does not change the Git index or create commits.

Set repository-specific commit-message guidance:

```bash
commitron convention set "Use feat(scope): summary; scopes are lowercase; include a ticket ID when one is present."
commitron convention show
commitron convention clear
```

This writes `.commitron.json` at the Git repository root. It contains guidance only, not API credentials. You can commit it to share conventions with teammates, or add it to `.gitignore` for local-only preferences. Keep the text focused on formatting rules; it is passed to the configured AI provider as prompt guidance.


Stage only the files you intend to include, then draft a commit message. You can use `commitron stage` to select exact changed paths interactively, or use Git directly:

```bash
git add path/to/file.py
commitron commit --dry-run
commitron commit
```

Other options:

```bash
commitron commit --style gitmoji --count 5
commitron commit --style plain
commitron commit --yes
```

`--yes` selects the first generated suggestion and skips the final commit confirmation. It does not skip the secret warning. `--dry-run` never creates a commit. Commitron never runs `git add .` automatically.

Explain a pasted Git error using the selected provider:

```bash
commitron git-help --error "fatal: not a git repository (or any of the parent directories): .git"
commitron git-help --error "fatal: refusing to merge unrelated histories" --context "running git pull"
```

Commitron asks before sending the error and optional context. It provides explanations and diagnostic suggestions only; it does not run suggested commands. Review AI advice before acting, especially if it involves changing repository state.

Analyze recent commit history:

```bash
commitron history --analyze --limit 20
```

This sends recent commit hashes, dates, subjects and bodies to the configured AI provider after confirmation. Commit messages can contain sensitive information; review your history and any heuristic secret warnings before approving. The analysis is a summary of commit metadata, not a code-level audit and not proof that a feature is correct or complete.

Explain changes using the selected provider:

```bash
commitron explain                 # staged changes
commitron explain --unstaged      # unstaged tracked-file changes
```

## Privacy and safety

Commitron sends the diff you staged to the provider you configured. It never
stages files for you, never pushes, and never rewrites history. Credentials live
in environment variables or the OS keychain — never in Commitron's config files.
Secret detection is a heuristic, not a scanner: what you stage is what gets sent.

The [safety model](docs/safety.md) lists every guarantee, states exactly which
command sends what, and names the limits worth knowing.

## Troubleshooting

Run `commitron doctor` first — it checks Python, Git, repository detection,
config validity, the active provider's credential, and endpoint reachability.

Common fixes, provider errors, and Windows specifics are in
[docs/troubleshooting.md](docs/troubleshooting.md).

## Development

```bash
python -m pip install -e ".[test]"
pytest
ruff check src tests
```

CI runs on every push: Linux across Python 3.11–3.14 (plus 3.15 as a preview that
is allowed to fail) and Windows on the bookend versions (3.11, 3.14). Separate
jobs build and validate the distribution and audit the runtime dependency
closure.

A separate [live workflow](.github/workflows/live.yml) calls a real provider on
demand and weekly, because the mocked suite cannot see a retired model or a
rejected request field. Set `GROQ_API_KEY` or `GEMINI_API_KEY` as a repository
secret to enable it; without the secret the job skips instead of failing.

macOS runs in its own [workflow](.github/workflows/macos.yml) — on demand, weekly,
and for release tags. Hosted macOS runners are scarce enough that a queued job is
sometimes cancelled after fifteen minutes without starting, so it does not gate
every push. macOS is supported and tested; it is simply not allowed to decide
whether a push is green. Provider network calls are mocked, so the suite needs no
API key; test a provider separately with your own key or a local model.

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) for local setup, the checks a change must pass, and the safety invariants this project will not trade away. By participating you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).

## Security

Report vulnerabilities privately via [GitHub security advisories](https://github.com/Error404-uv/commitron/security/advisories/new). See [SECURITY.md](SECURITY.md) for scope, timelines, and the security design notes.

## License

MIT. See [LICENSE](LICENSE).