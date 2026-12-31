# Getting started

## Requirements

- **Python 3.11 or newer** (CI covers 3.11–3.14, plus 3.15 as a preview)
- **Git** on your `PATH`
- A provider: an API key for a hosted model, or a local Ollama server

## Install

```bash
pip install commitron
```

Inside a virtual environment is recommended:

```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install commitron
```

Verify:

```bash
commitron --version
commitron doctor
```

`doctor` checks Python, Git, whether you are inside a repository, the config
file, the credential for the active provider, and whether the provider endpoint
is reachable.

## Pick a provider

The default is Gemini. For a free tier, Gemini or Groq is the quickest start.

```bash
# Gemini (default)
export GEMINI_API_KEY="..."          # Windows PowerShell: $env:GEMINI_API_KEY="..."
```

Switch provider whenever you like, then ask the provider which models your key
can actually use:

```bash
commitron config set provider groq
commitron models                      # everything this key unlocks
commitron models --set                # pick one from that list
commitron config set model llama-3.3-70b-versatile   # or set it directly
```

Store the key in your OS keychain instead of the environment:

```bash
pip install "commitron[secure-store]"
commitron auth set groq
```

See [providers.md](providers.md) for every option, default model, and key name.

## First commit

Stage only what belongs in the commit:

```bash
git add src/auth.py tests/test_auth.py
commitron commit
```

```
╭─ Suggested commit messages ──────────────────────────────────────╮
│ 1. feat(auth): add JWT refresh token support                     │
│ 2. feat(auth): renew expired tokens automatically               │
│ 3. fix(auth): handle malformed refresh response                 │
╰──────────────────────────────────────────────────────────────────╯
Choose a number, e to edit, or c to cancel (1):
```

Pick a number, press `e` to write your own, or `c` to cancel. Commitron then
asks for confirmation before running `git commit`. Nothing is committed until
you agree.

Want to see the message without committing? Add `--dry-run`:

```bash
commitron commit --dry-run
```

## Optional: make `git commit` do it

Running `commitron commit` is explicit and easy to remember. The other option is
to leave your habits alone and let a Git hook fill the message in:

```bash
commitron hook install
git add src/auth.py
git commit              # editor opens with a message already written
```

You still read it and save it yourself. `commitron hook install --style gitmoji`
records a different style; `commitron hook uninstall` removes it; `commitron hook
status` says what is installed.

The hook deliberately stays quiet when you already decided the message
(`-m`, `--amend`, merges) and when the staged diff looks like it contains a
credential. Skip it for one command with `COMMITRON_HOOK_DISABLE=1 git commit ...`

See [the CLI reference](cli-reference.md#hook) for the full behaviour.

## Styles

```bash
commitron commit --style conventional   # feat(auth): add JWT refresh (default)
commitron commit --style gitmoji        # ✨ add JWT refresh support
commitron commit --style plain          # add JWT refresh token support
```

Generate more options with `--count` (1–5):

```bash
commitron commit --count 5
```

## Make it yours

Set a repository-wide convention that Commitron honours for every message in
that project:

```bash
commitron convention set "Use the ticket ID, then an imperative summary. Example: ABC-123 add retry logic"
commitron convention show
```

That is stored in `.commitron.json` at the repository root and can be committed
so the whole team benefits.

## Everyday commands

```bash
commitron status                 # branch and changed files
commitron diff --stat            # compact summary of staged changes
commitron files                  # exactly which paths are staged
commitron explain                # plain-English explanation of the staged diff
commitron stage                  # choose files interactively, one by one
commitron history --analyze      # summarise recent commits with AI
commitron branch suggest -d "add OAuth login"   # propose a branch name
commitron split                  # group staged files into logical commits
commitron split --hunks          # group hunks instead, when one file holds two changes
commitron split --hunks --apply  # do it: stage and commit each group in order
```

## Uninstall

```bash
pip uninstall commitron
```

Your config lives at the path printed by `commitron config path`; delete it if
you want a clean slate. Keys saved with `commitron auth set` are removed with
`commitron auth delete <provider>`.