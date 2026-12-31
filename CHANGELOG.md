# Changelog

## 1.0.0rc10 — No key-shaped literals in the shipped tree

- Removed every credential-shaped literal from the test suite. `tests/test_safety.py` asserted that the detector fires on a GitHub, Slack and Stripe token, and did it by keeping token-shaped strings in the source. They are assembled at run time now; the assertions are unchanged.
- The reason is not that the old values were live. It is that a key-shaped string in a repository is indistinguishable from a leak to a reviewer, to push protection, and to every secret scanner in a CI pipeline. A fixture only needs the shape, so the shape is what gets built.
- A scan of the full object database with the rule set Commitron ships reports no key-shaped content in the current tree. Older commits still contain the previous fixtures, including a deleted `tests/test_cli_coverage.py`; values that were ever real should be rotated, since rewriting history does not reach a clone that already exists.
- The sdist builds for 1.0.0rc4 and 1.0.0rc5 on PyPI include the older test files and cannot be changed. This release is the first whose archives are clean.

## 1.0.0rc9 — Hunk-level splitting

`commitron split` grouped whole files, which did not help with the case that actually makes a diff messy: one file holding two unrelated changes. `commitron split --hunks` groups individual hunks, and `--apply` carries the plan out.

- `split --hunks` shows the plan and touches nothing. `split --hunks --apply` stages exactly the selected hunks and commits each group in order, after printing the plan and asking once.
- Paths that cannot be split safely are refused before any prompt: binary content, renames, copies, symlinks, submodules, and files without a trailing newline. Nothing is sent when one is present; unstage it and retry.
- Every hunk must be assigned exactly once. A plan that invents an id, drops a hunk, or repeats one is rejected, and so is a plan that collapses to a single group.
- Safety gate: before anything is staged, each file is rebuilt from *all* its hunks and compared **by object id** with the blob already in the index. Wrong hunk arithmetic, a mangled encoding, or an unsupported file type all fail that check, and the command refuses rather than write a plausible but wrong tree.
- Staging works by rebuilding content and pointing the index entry at a new blob, not by applying patches. A hunk's line numbers stop matching once an earlier commit consumes a neighbouring hunk, so a multi-step plan would drift.
- `docs/safety.md` now states plainly which two commands write to the index, since "never stages" was no longer true.

Also fixes a byte-fidelity bug in the Git plumbing: `run_git` read subprocess output in text mode, which applies universal-newline translation (CRLF to LF on read, LF to CRLF on write). Content read back from Git then hashed differently from the object it came from, which silently breaks any blob-level work. It now reads bytes and decodes explicitly.

## 1.0.0rc8 — Cost visibility and a live provider check

- **`--verbose` now reports what a request will send and cost.** It already printed an estimated input token count; it now also names the response budget and, when you supply prices, an estimated cost. Commitron ships no price table on purpose: list prices change, differ per plan, and are discounted for cached input, so the arithmetic uses your numbers — `COMMITRON_PRICE_INPUT_PER_M` and `COMMITRON_PRICE_OUTPUT_PER_M` in US dollars per million tokens. A non-numeric or negative price is reported and ignored rather than silently producing a wrong figure.
- **New `Live provider smoke test` workflow.** The unit suite mocks every provider, which is why a retired Anthropic model and a rejected request field both shipped with CI green. This workflow calls the real API: it lists the models the key can use, then generates a message from a small real diff. It runs on demand for any provider and weekly on the schedule, and skips cleanly when the provider's secret is not configured. It is deliberately outside the push gate — it needs secrets, costs quota, and a provider outage should not paint the branch red.

## 1.0.0rc7 — Git hook integration

- **New `commitron hook install`.** Writes a `prepare-commit-msg` hook so a normal `git commit` arrives with an AI-written message already in the editor. The workflow does not change: stage, type `git commit`, then read, edit, or clear the message before saving. Nothing is committed for you.
  - `--style conventional|gitmoji|plain` is recorded in the hook; `hook uninstall` removes it and restores any backup; `hook status` reports the current state.
  - If a `prepare-commit-msg` hook from another tool already exists, installation refuses and explains why; `--force` backs it up to `prepare-commit-msg.pre-commitron` before replacing it.
  - The interpreter is baked in at install time. `command -v` guessing is unreliable because a hook does not inherit the interactive `PATH`, so a virtualenv install was silently skipped.
- The hook is fail-soft by construction: every path exits 0, so a provider outage, a missing key, or a malformed response can never block a commit.
- The hook **refuses to transmit a diff that looks like it contains a credential**. It has nobody to ask, so it declines and says so on stderr; `commitron commit` remains the interactive path that can show the warning and ask for confirmation.
- `git commit -m`, `--amend`, merges, squashes and template commits are left untouched — the hook only fills a message that does not exist yet.
- Disable it for a single command with `COMMITRON_HOOK_DISABLE=1 git commit ...`.

## 1.0.0rc6 — Provider correctness and repository cleanup

- **New `commitron models` command.** Lists every model the configured credential can use, asked of the provider directly rather than read from a baked-in catalogue, so regional, beta and subscription-only models appear without a release. `--filter TEXT` narrows a long list, `--provider NAME` queries another provider, and `--set` prompts for a number or an exact ID and saves it. Each provider is queried in its own dialect (`/v1/models`, Gemini's `models` endpoint with a header key, Ollama's `/api/tags`) and a rejected key surfaces the provider's message instead of an empty list.
- Fixed a command-registration drift: `main()` kept a hardcoded copy of the command names, so any newly added command was folded into `commit` and failed with `unrecognized arguments`. The list is now derived from the parser.

- **Anthropic requests were broken.** The default model, `claude-3-haiku-20240307`, was retired upstream on 2026-04-20, so every Anthropic call returned 404. The default is now `claude-haiku-5-5` (active, retirement not sooner than 2027-10-07).
- **Anthropic payloads no longer send sampling parameters.** Anthropic removed `temperature`, `top_p`, and `top_k` for current models, and earlier API versions return 400 when a non-default value is sent to Claude 4.7 and later. The adapter omits them and relies on Anthropic's defaults; a regression test asserts none are present.
- Model IDs can be retired at any time. `docs/providers.md` now explains that a retired ID fails hard instead of falling back, and how to check and change it. Any model the provider publishes can be selected with `commitron config set model <id>`.
- Provider documentation still described a three-provider era in five places: the requirements bullet, the `auth` examples, the key-precedence note, the environment variable list, and the per-provider model override list. All corrected.
- Replaced the duplicated "Choose an AI provider" README section with one accurate section that defers to `docs/providers.md`.
- Packaging is `pyproject.toml` plus `MANIFEST.in` only: `setup.cfg`, `setup.py`, and `requirements.txt` are removed, so the version and dependency list have a single source of truth.
- Removed the legacy `smart_commit.py` entry point and its two tests. The `commitron` console script has been the supported entry point since 1.0.0rc1.

## 1.0.0rc5 — Doctor output rendering fix

- Fix `commitron doctor` output: status markers now use styled text spans instead of embedded Rich markup, so piped/non-TTY output shows clean `OK` / `FAIL` instead of raw `[green]OK[/green]` tags. Also prevents markup injection from the detail column (config paths, Git version strings).

## 1.0.0rc4 — Multi-provider extensibility, retry logic, and debug output

- Extend AI provider support: **Gemini, OpenAI, Ollama** plus new built-ins **Anthropic, Groq, DeepSeek, OpenRouter**. All are configurable via `commitron config set provider <name>`; their keys are read from environment variables or the OS keychain (`commitron auth set <name>`). Ollama needs no API key.
- Make the provider layer extensible via `register_provider(name, provider_class, key_env, default_model, default_url)`: new providers can be added without touching core validation.
- Add automatic retry on transient AI errors (HTTP 429 rate limits, 5xx server errors, timeouts) using exponential backoff, configurable via `COMMITRON_RETRY_COUNT` (default 3) and `COMMITRON_RETRY_DELAY` (default 1.0s). Local providers (Ollama on localhost) default to 1 retry.
- Add `--verbose` / `-v` to print provider, model, and request size when generating messages (now on `commit`, `explain`, `branch suggest`, `split`, `history --analyze`, `git-help`). Verbose mode also reports retry progress ("attempt N/M").
- Add `commitron doctor` to diagnose environment health: Python version, Git availability, repository detection, config validity, credential status, and provider network reachability with a pass/fail summary.
- Add `commitron config path` to print the configuration file location.
- Clarify `auth set`: API-key storage now supported for Gemini, OpenAI, Anthropic, Groq, DeepSeek, and OpenRouter; `auth status` lists every provider.
- Document cross-platform support (Windows, macOS, and all mainstream Linux distros) and the universal `py3-none-any` wheel.



## 1.0.0rc2 — Safety and release-candidate fixes

- Replaced the legacy root `smart_commit.py` implementation (which could offer `git add .`) with a compatibility shim that delegates to the maintained CLI.
- Validate branch names with Git before create/switch operations, preventing option-like names from being interpreted as Git flags.
- Reject malformed custom API URLs containing query strings, fragments, invalid ports, whitespace, or control characters.
- Block HTTP redirects for provider requests so API credentials are not forwarded through unexpected redirect chains.
- Bound provider response bodies to 2 MB and handle non-text OpenAI content blocks safely.
- Reject non-object existing `.commitron.json` files before attempting to update them.
- Expanded regression tests for branch argument safety, endpoint validation, provider response limits, and legacy entry-point behavior.
- Added CI dependency-audit and package-metadata validation steps.

## 1.0.0rc1 — Release candidate and verification hardening

- Reproducible test configuration now includes coverage measurement and an 80% minimum line-coverage gate in CI.
- CI now runs linting, tests, coverage enforcement, and source/wheel builds on the configured Windows, Linux, and macOS Python matrix.
- Interactive terminal input now handles end-of-input cleanly and exits without continuing an operation.
- Versioned as a release candidate, not a stable 1.0 release: live provider and native keychain tests plus actual hosted CI runs are still required.

## 0.9.0 — Interactive staging and credential storage

- Added `commitron stage` to review changed paths and stage only explicitly selected files.
- Used NUL-delimited Git status output and literal Git pathspecs to handle spaces and pathspec-like filenames safely.
- Added optional OS credential-manager integration through the `secure-store` extra; environment variables retain precedence and credentials remain outside config/profile files.
- Added `auth set`, `auth status`, and `auth delete` commands without displaying secret values.
- Rejected known plaintext/fail/null keyring backends rather than silently storing credentials insecurely.
- Fixed root-level pytest discovery for the `src/` package layout.
- Added tests for selective staging, cancellation, unusual filenames, credential precedence, and keyring behavior.


## 0.8.0 — Interactive profile management

- Replaced the misleading profile-list menu shortcut with a complete interactive profile manager.
- Added menu workflows to list, save, apply, and delete profiles.
- Added an overwrite confirmation before replacing an existing profile from the interactive menu.
- Added tests for profile-menu CRUD flows, overwrite confirmation, empty-profile states, and malformed configuration handling.
- Configuration updates now reject malformed existing setting types instead of silently dropping them and potentially resetting user settings.


## 0.7.0 — Interactive terminal and configuration profiles

- Added `commitron menu`, a guided terminal menu for common Git workflows and settings.
- Added `commitron config wizard` for interactive provider/model/endpoint configuration.
- Added named AI configuration profiles: `config profile save|list|use|delete`.
- Profiles store provider, model, and base URL only; API credentials are supplied through environment variables or the optional OS keychain.
- Profile files are written atomically with restrictive POSIX permissions where supported.
- Added validation for profile names, provider values, and endpoint security.
- Menu actions delegate to existing CLI commands; they do not bypass existing confirmation and privacy gates.

## 0.6.0 — 2026-11-07

- Added `git-help` to explain user-supplied Git errors with safe, non-executing diagnostic guidance after explicit data-sharing confirmation.
- Added `history --analyze` to summarize recent commit metadata after explicit data-sharing confirmation.
- Added bounded structured history retrieval and validation for AI analysis inputs and outputs.
- Added tests for history metadata parsing, prompt-injection boundaries, input limits, CLI parsing, and confirmation gates.
- Documented the privacy implications and limitations of metadata-only history analysis.


## 0.5.0 — 2026-11-07

- Added AI branch-name suggestions with explicit data-sharing confirmation, strict lowercase prefix/name checks, Git-native branch-name validation, and duplicate-branch rejection; suggestions never create branches automatically.
- Added file-level logical commit grouping from staged changes with strict JSON validation and exact changed-file coverage. The command is advisory and never modifies the index or commits.
- Added repository-specific commit-message conventions stored in `.commitron.json`, with `show`, `set`, and `clear` commands. Symlinked project config files are rejected on read and write.
- Applied project conventions to AI-generated commit-message candidates.
- Added tests for branch suggestions, logical grouping validation, repository conventions, and non-mutating CLI behavior.
- Updated CI to current checkout/setup-python action majors and Python 3.11–3.15 across Windows, macOS, and Linux.
- Documented the limits of file-level grouping and the privacy implications of project convention text.


## 0.4.1 — 2026-11-07

- Validate AI commit-message format, uniqueness, 72-character subject length, and requested candidate count.
- Move Gemini, OpenAI, and Ollama into separate adapters behind a shared provider contract.
- Replace silent diff truncation with lossless chunk processing and an explicit maximum-size guard.
- Expand heuristic secret detection patterns.
- Render untrusted Git and AI text as literal Rich `Text` objects.
- Raise the supported Python baseline to 3.11 and update the CI matrix to Python 3.11–3.13.


## 0.4.0

- Added provider-neutral AI generation for Gemini, OpenAI Chat Completions, and Ollama.
- Added `commitron explain` for staged and unstaged tracked-file diffs.
- Added per-user configuration commands with environment-variable overrides.
- Kept API keys out of the config file and rejected remote non-HTTPS custom endpoints.
- Added tracked changed-file listing and staged/unstaged diff summaries.
- Expanded tests for configuration, provider response parsing, prompts, and CLI parsing.

## 0.3.0

- Reorganized the application into an installable `src/` package.
- Added `commitron` CLI and retained `smart-commit` plus the legacy script launcher.
- Added status, staged diff, history, and branch commands.
- Removed automatic `git add .`; commits now use only the existing index.
- Added staged-diff privacy warnings, bounded diff submission, API timeout, and clearer errors.
- Replaced the legacy Gemini SDK dependency with a standard-library REST adapter.
- Added pytest coverage and a Windows/macOS/Linux CI matrix.