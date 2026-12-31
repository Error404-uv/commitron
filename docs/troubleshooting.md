# Troubleshooting

Start with `commitron doctor`. It checks the environment and names the failing
piece, which resolves most issues before you read further.

```bash
commitron doctor
```

## Installation

**`commitron: command not found`**

The scripts directory is not on your `PATH`. Either activate the environment you
installed into, or call the module:

```bash
python -m commitron --version
```

**`ERROR: No matching distribution found for commitron`**

Your interpreter is older than 3.11.

```bash
python --version
```

On Debian/Ubuntu the default `python3` can be 3.10; install a newer one and use
it explicitly, or create a venv from a 3.11+ interpreter.

**`ModuleNotFoundError: No module named 'commitron'`**

You are in a different environment than the one you installed into. Compare
`python -c "import sys; print(sys.executable)"` with where `pip install` ran.

## Credentials

**`No <provider> API key found`**

Set the environment variable for the active provider, or store the key:

```bash
commitron config show          # which provider is active
commitron auth status          # which credential Commitron sees
export GROQ_API_KEY="..."      # or the variable for that provider
```

Windows PowerShell uses `$env:GROQ_API_KEY = "..."`; Command Prompt uses
`set GROQ_API_KEY=...`. In PowerShell, `set` alone prints variables and does not
assign.

**`No supported secure OS credential backend is active`**

`commitron auth set` requires a real keychain. On headless Linux there usually
is none — use the environment variable instead. Commitron refuses plaintext
backends on purpose.

**The key is set but the request still fails with 401**

Check whether an older value is stored in the keychain. The environment variable
wins, so a stale keychain entry is only used when the variable is unset.
`commitron auth delete <provider>` clears it.

## Provider errors

**HTTP 429 or "rate limit"**

Quota exhausted or too many concurrent requests. Wait, switch provider, or lower
`--count`. Retries already back off automatically; `--verbose` shows each one.

**HTTP 404 with a model name**

The model string is not valid for that provider. Check spelling, or clear it and
fall back to the default:

```bash
commitron config set model ""
```

**`AI request failed after 3 attempts`**

Network problem, blocked egress, or a proxy. Confirm the endpoint is reachable —
`doctor` does a TCP check. Behind a corporate proxy, set the base URL to your
gateway.

**Ollama: connection refused**

The daemon is not running:

```bash
ollama serve
ollama list          # confirm the model is actually pulled
```

Local endpoints default to a single retry, so failures surface quickly.

## Diff and repository

**`No staged changes found`**

That is deliberate — Commitron never stages for you.

```bash
git add src/auth.py
commitron commit
```

Or use `commitron stage` to pick files interactively.

**`Staged diff exceeds the safe processing limit`**

Too many chunks. Split the change into smaller commits, or stage a subset. No
content was sent.

**`fatal: not a git repository`**

You are outside a working tree. `cd` into the repository. Subdirectories are
fine; `git` walks upward.

**Messages ignore my project's style**

A convention file overrides generic style validation:

```bash
commitron convention show
commitron convention set "..."   # or: commitron convention clear
```

## The Git hook

**`git commit` opens with an empty message**

The hook ran but declined. It is silent by design for: nothing staged, an existing
message, a `-m`/`--amend`/merge commit, a diff that looks like it contains a
secret, or a provider that failed. Check the environment and the diff:

```bash
commitron hook status
commitron doctor
git diff --cached | head -40
```

Then run `commitron commit` directly — it asks before sending and tells you what
went wrong.

**The hook does nothing after I upgraded Python or moved my virtualenv**

The interpreter is recorded at install time. Reinstall to record the new one:

```bash
commitron hook uninstall
commitron hook install
```

**`A prepare-commit-msg hook already exists`**

Another tool owns that file. `commitron hook install --force` backs it up to
`prepare-commit-msg.pre-commitron` and installs ours; `commitron hook uninstall`
puts the backup back.

**Skip it once**

```bash
COMMITRON_HOOK_DISABLE=1 git commit -m "..."
```

## Output and prompts

**`Run 'commitron auth set' from an interactive terminal`**

Prompts need a TTY so keys are not echoed into logs. Run it directly in your
terminal, not through a script or CI job.

**Colours look wrong or markup is visible**

Set `NO_COLOR=1` for plain output. If the terminal width confuses the box drawing,
narrow the window or pipe through `cat`.

**`doctor` shows raw text in CI logs**

Fixed in 1.0.0rc5. Upgrade:

```bash
pip install --upgrade commitron
```

## Windows specifics

**`'commitron' is not recognized`** — add Python's `Scripts` directory to
`PATH`, or use `python -m commitron`.

**Line-ending warnings from Git** (`LF will be replaced by CRLF`) — harmless,
from `core.autocrlf`. It does not affect the generated message.

**Long paths** — enable long path support in Git
(`git config --system core.longpaths true`) if your repository nests deeply.

## Still stuck

```bash
commitron --version
commitron doctor
commitron commit -v --dry-run
```

Open an issue with those three outputs, your OS, and your Python version. Redact
API keys and repository contents first. For security problems, use
[private reporting](../SECURITY.md) instead.