# CLI reference

Every command, every flag. `commitron <command> --help` prints the same
information in your terminal.

## Global

```
commitron [--version] [--help] [<command>] [<command options>]
```

| Flag | Meaning |
| --- | --- |
| `--version` | Print the version and exit |
| `-h`, `--help` | Show help |

Running `commitron` with no command is treated as `commitron commit`.

`--verbose` / `-v` is available on every command that talks to a model. It
prints the provider, the model, an estimated request size, and each retry
attempt.

## commit

Generate commit messages from the staged diff.

```
commitron commit [--dry-run] [--style {conventional,gitmoji,plain}]
                 [--count N] [-y|--yes] [--allow-secrets] [-v]
```

| Flag | Default | Meaning |
| --- | --- | --- |
| `--dry-run` | off | Show the chosen message; never create a commit |
| `--style` | `conventional` | `conventional`, `gitmoji`, or `plain` |
| `--count` | 3 | Number of candidate messages, 1–5 |
| `-y`, `--yes` | off | Skip the final confirmation and commit the first suggestion |
| `--allow-secrets` | off | Skip the heuristic secret warning |
| `-v`, `--verbose` | off | Print provider, model, size, and retry attempts |

Examples:

```bash
commitron commit
commitron commit --style gitmoji --count 5
commitron commit --dry-run
commitron commit -y            # straight to a commit with option 1
```

Large diffs are split into ordered chunks, summarised, then combined. Diffs
beyond the safe chunk limit are refused **before** anything is sent. An
unusually large diff triggers an explicit confirmation because multi-chunk
analysis costs more provider quota.

Commitron never stages anything. If nothing is staged you get a message telling
you so, not a `git add`.

## explain

Explain the staged changes in plain English.

```
commitron explain [--unstaged] [--allow-secrets] [-v]
```

| Flag | Meaning |
| --- | --- |
| `--unstaged` | Explain working-tree changes instead of staged ones |
| `--allow-secrets` | Skip the heuristic secret warning |

The model is asked for purpose, file-level changes, risks, and sensible tests,
and is told not to claim behaviour the diff does not show.

## split

Suggest logical commit groups from staged files. Suggests only — it does not
stage, unstage, or commit.

```
commitron split [--hunks] [--apply]
                [--style {conventional,gitmoji,plain}] [--allow-secrets] [-v]
```

Without `--hunks`, grouping is by file: every staged path lands in exactly one
group. That cannot help when one file holds two unrelated changes.

With `--hunks`, grouping is by hunk, so a single file can span several commits:

```console
$ commitron split --hunks
┌─ Commit 1 of 2 ─────────────────────────────────────────────┐
│ Message: fix(auth): reject tokens with no expiry claim      │
│ Reason: guards the decoder against a missing claim          │
│ Hunks:                                                      │
│   - src/auth/tokens.py#1                                    │
└─────────────────────────────────────────────────────────────┘
Plan only: the index was not touched.
```

`--apply` executes the plan: for each group it stages exactly those hunks and
commits them, in order. It prints the plan and asks once before touching
anything, and needs an interactive terminal.

```console
$ commitron split --hunks --apply
Create 2 commits from these hunks? Each is staged and committed in order. [y/N]:
[1/2] fix(auth): reject tokens with no expiry claim
[2/2] chore: rename the filler marker
Created 2 commit(s). The index matches the working tree.
```

Every hunk must be assigned exactly once; a plan that invents an id, drops one,
or repeats one is rejected. Paths that cannot be split — binary content, renames,
copies, symlinks, submodules, or a file with no trailing newline — are refused
before any prompt, and nothing is sent.

Before anything is staged, every file is rebuilt from its hunks and the result is
compared, by object id, with the blob already in the index. If the rebuild does
not reproduce it byte for byte, the tool refuses rather than commit a tree that
looks right.

Requires at least two staged files. Every staged path must appear in exactly one
group; a response that omits, duplicates, or invents a path is rejected.

## stage

Interactively stage whole files, one selection at a time.

```
commitron stage
```

Prints every changed and untracked path with a number, then stages only what you
list. Whole files, not individual hunks. `c` cancels.

## diff / files / status

```bash
commitron diff                 # staged diff
commitron diff --unstaged      # working-tree diff
commitron diff --stat          # compact change summary
commitron files                # staged paths
commitron files --unstaged     # changed paths in the working tree
commitron status               # branch plus short status
```

## history

```bash
commitron history              # last 10 commits
commitron history -n 25        # last 25
commitron history --analyze    # AI summary of recent commits
```

`--analyze` sends commit subjects and bodies only, and asks for explicit
confirmation first. It is limited to 100 commits per request.

## branch

```bash
commitron branch                        # list branches
commitron branch create feat/login      # create and switch
commitron branch switch main            # switch
commitron branch suggest -d "add OAuth login"
```

Names are validated with `git check-ref-format --branch` before anything runs, so
an option-like or malformed name cannot reach Git as a flag. `suggest` only
prints a name; it never creates the branch.

## git-help

Explain a Git error and suggest safe diagnostics.

```bash
commitron git-help --error "fatal: not a git repository"
commitron git-help --error "..." --context "running git rebase -i"
```

The prompt instructs the model not to recommend destructive commands as routine
fixes and never to execute anything. Confirmation is required before the error
text is sent.

## convention

Repository-specific commit guidance, stored in `.commitron.json`.

```bash
commitron convention set "Use the ticket ID then an imperative summary"
commitron convention show
commitron convention clear
```

When a convention exists, generated messages follow it and generic style
validation steps aside.

## config

```bash
commitron config show              # effective settings and file path
commitron config path              # just the path
commitron config set provider groq
commitron config set model llama-3.3-70b-versatile
commitron config set base_url https://gateway.internal/v1
commitron config wizard            # interactive setup
```

### config profile

```bash
commitron config profile list
commitron config profile save work
commitron config profile use work
commitron config profile delete work
```

Profiles contain provider, model, and base URL. Never keys.

## auth

```bash
commitron auth status              # per-provider credential state
commitron auth set groq            # prompts, input not echoed
commitron auth delete groq
```

Requires `pip install "commitron[secure-store]"`. Environment variables take
precedence over the keychain. Only Gemini, OpenAI, Anthropic, Groq, DeepSeek,
and OpenRouter can store a key.

## hook

Put Commitron inside `git commit` itself.

```
commitron hook {install,uninstall,status} [--style S] [--force]
```

| Action | Effect |
| --- | --- |
| `install` | Write `.git/hooks/prepare-commit-msg` for this repository |
| `uninstall` | Remove it, restoring any hook it replaced |
| `status` | Report whether it is installed, and in which style |

| Flag | Meaning |
| --- | --- |
| `--style` | `conventional` (default), `gitmoji`, or `plain`; recorded in the hook |
| `--force` | Back up a `prepare-commit-msg` hook from another tool and replace it |

A normal commit becomes:

```console
$ git add src/greet.py
$ git commit
# editor opens with:
feat(greet): add greeting helper
```

You read it, edit it, or delete it before saving. Nothing is committed until you
save, and Commitron never rewrites an existing message.

**When the hook stays silent** — deliberately, in every one of these cases:

- `git commit -m "..."` or `-F` (you already wrote the message)
- `--amend`, merges, squashes, and `-t` templates
- the message file already has non-comment content
- nothing is staged
- the staged diff looks like it contains a credential (a warning is printed)
- the provider fails, the key is missing, or the response is unusable

Disable for one command: `COMMITRON_HOOK_DISABLE=1 git commit ...`
Disable everywhere: `commitron hook uninstall`

## prepare-commit-msg

Internal. Called by the hook as `commitron prepare-commit-msg <file> [source] [sha]`.
The hook script passes Git's arguments through; there is no reason to run it by
hand. It never prompts, writes only to the message file, and always exits 0.

## models

List every model your credential can use, straight from the provider.

```
commitron models [--provider NAME] [--filter TEXT] [--set]
```

| Flag | Meaning |
| --- | --- |
| `--provider` | Query a different provider than the configured one |
| `--filter` | Only show IDs containing TEXT, case-insensitive |
| `--set` | Prompt for a number or an exact ID, then save it |

This is not a catalogue baked into Commitron. The list is whatever the provider
returns for your key, so subscription-only, regional, and brand-new models appear
without a release.

```console
$ commitron models --provider groq --filter coder
 Groq models (2)
 #   Model
 1   qwen-2.5-coder-32b
 2   qwen-2.5-coder-32b-instruct

Save one with 'commitron config set model <id>', or re-run with --set to pick here.
```

Each provider is asked in its own dialect: `/v1/models` for OpenAI, Groq, DeepSeek,
OpenRouter and Anthropic; the Gemini `models` endpoint with the key in a header;
`/api/tags` for Ollama. A rejected key surfaces the provider's own message instead
of an empty list. The current model is marked in the table.

Pick interactively:

```console
$ commitron models --set
Model number, or an exact model ID (blank to cancel): 2
Saved: provider groq, model qwen-2.5-coder-32b-instruct.
```

## doctor

```bash
commitron doctor
```

Checks Python version, Git executable, repository detection, config validity,
the active provider's credential, and endpoint reachability. Exits non-zero if
any check fails.

## menu

```bash
commitron menu
```

Guided terminal menu covering status, diff, commit, explain, history, settings,
and profiles. Menu actions call the same handlers and keep the same
confirmations.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Success, or a deliberate cancel |
| 1 | Nothing to do, an AI/provider error, or a failed check |
| 2 | Invalid argument |
| 130 | Interactive input closed unexpectedly |

## Environment variables

| Variable | Purpose |
| --- | --- |
| `GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GROQ_API_KEY`, `DEEPSEEK_API_KEY`, `OPENROUTER_API_KEY` | Provider keys |
| `COMMITRON_PROVIDER`, `COMMITRON_MODEL`, `COMMITRON_BASE_URL` | Override config for one session |
| `COMMITRON_RETRY_COUNT`, `COMMITRON_RETRY_DELAY` | Retry behaviour |
| `COMMITRON_VERBOSE` | `1` enables the same diagnostics as `--verbose` |
| `COMMITRON_PRICE_INPUT_PER_M`, `COMMITRON_PRICE_OUTPUT_PER_M` | Your own price per million tokens; `--verbose` then prints an estimated cost |
| `COMMITRON_HOOK_STYLE` | Style for messages written by the Git hook |
| `COMMITRON_HOOK_DISABLE` | `1` makes the Git hook do nothing |