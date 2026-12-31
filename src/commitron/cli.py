"""Command-line interface for Commitron."""
import argparse
import getpass
import os
import sys
from pathlib import Path
from typing import List

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table
from rich.text import Text

from . import __version__
from .ai import (AIError, MAX_DIFF_CHUNKS, explain_changes, explain_git_error, generate_messages,
                 split_diff, suggest_branch_name, suggest_logical_commits, summarize_history)
from .git_ops import (GitError, branches, commit, create_branch, current_branch,
                      staged_diff_with_context,
                      diff_stat, ensure_repo, files_changed, history, history_entries, run_git,
                      staged_diff, status_porcelain, switch_branch, unstaged_diff, repository_root,
                      worktree_changes, stage_paths)
from .safety import find_secret_warnings
from .credentials import (CredentialError, credential_status, get_credential, set_credential,
                          delete_credential, PROVIDER_ENV)
from .config import (config_path, load_config, save_config, load_project_convention,
                     save_project_convention, list_profiles, save_profile, use_profile, delete_profile)

console = Console()


# ---------------------------------------------------------------------------
# Helper: list all provider names known to Commitron
# ---------------------------------------------------------------------------
def _auth_providers() -> List[str]:
    """Return the list of providers that accept an API key (auth commands)."""
    from .providers import PROVIDERS, PROVIDER_KEY_VARS
    return sorted(k for k in PROVIDERS if PROVIDER_KEY_VARS.get(k))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="commitron", description="A safer AI-powered Git assistant")
    parser.add_argument("--version", action="version", version=f"Commitron {__version__}")
    parser.add_argument("--verbose", "-v", action="store_true", help="Print detailed AI request/debug output")
    sub = parser.add_subparsers(dest="command")

    commit_parser = sub.add_parser("commit", help="Generate a commit message from staged changes")
    commit_parser.add_argument("--verbose", "-v", action="store_true", help="Print detailed AI request/debug output")
    commit_parser.add_argument("--dry-run", action="store_true", help="Preview only; never create a commit")
    commit_parser.add_argument("--style", choices=["conventional", "gitmoji", "plain"], default="conventional")
    commit_parser.add_argument("--count", type=int, default=3)
    commit_parser.add_argument("-y", "--yes", action="store_true", help="Skip final commit confirmation")
    commit_parser.add_argument("--allow-secrets", action="store_true", help="Skip the heuristic secret warning")

    auth_parser = sub.add_parser("auth", help="Manage API credentials in the OS keychain")
    auth_sub = auth_parser.add_subparsers(dest="auth_action", required=True)
    auth_set = auth_sub.add_parser("set", help="Save a provider API key in the OS keychain")
    auth_set.add_argument("provider", choices=_auth_providers(),
                          help="API key provider. (Ollama has no API key to store; set the model via 'commitron config'.)")
    auth_delete = auth_sub.add_parser("delete", help="Delete a provider API key from the OS keychain")
    auth_delete.add_argument("provider", choices=_auth_providers())
    auth_sub.add_parser("status", help="Show credential availability without revealing secrets")

    sub.add_parser("menu", help="Open the interactive terminal menu")
    sub.add_parser("status", help="Show Git status and current branch")
    sub.add_parser("doctor", help="Check environment health: Git, config, credentials, provider reachability")
    models_parser = sub.add_parser(
        "models", help="List the models your API key can use, and optionally pick one")
    models_parser.add_argument(
        "--provider", help="Provider to query (default: the configured provider)")
    models_parser.add_argument(
        "--filter", dest="filter_text", default="", metavar="TEXT",
        help="Only show model IDs containing TEXT")
    models_parser.add_argument(
        "--set", action="store_true", dest="choose",
        help="Prompt for a model from the list and save it")
    hook_parser = sub.add_parser(
        "hook", help="Install the prepare-commit-msg hook so a normal 'git commit' fills in the message")
    hook_sub = hook_parser.add_subparsers(dest="hook_action", required=True)
    hook_install = hook_sub.add_parser("install", help="Install the hook in this repository")
    hook_install.add_argument(
        "--style", choices=["conventional", "gitmoji", "plain"],
        help="Style for hook-generated messages (default: conventional)")
    hook_install.add_argument(
        "--force", action="store_true",
        help="Back up and replace a prepare-commit-msg hook written by another tool")
    hook_sub.add_parser("uninstall", help="Remove the hook, restoring any backup")
    hook_sub.add_parser("status", help="Report whether the hook is installed")

    prepare_parser = sub.add_parser(
        "prepare-commit-msg", help="Internal: invoked by the Git hook")
    prepare_parser.add_argument("message_file", help="Path to the commit message file Git created")
    prepare_parser.add_argument("source", nargs="?", default="", help="Message source reported by Git")
    prepare_parser.add_argument("sha", nargs="?", default="", help="Commit SHA for amend/rebase cases")
    prepare_parser.add_argument(
        "--style", choices=["conventional", "gitmoji", "plain"],
        help="Override the style recorded in the hook")

    sub.add_parser("stage", help="Interactively stage only selected changed paths")
    diff_parser = sub.add_parser("diff", help="Show a Git diff")
    diff_parser.add_argument("--unstaged", action="store_true", help="Show unstaged working-tree changes")
    diff_parser.add_argument("--stat", action="store_true", help="Show a compact change summary")
    explain_parser = sub.add_parser("explain", help="Explain staged changes with the configured AI provider")
    explain_parser.add_argument("--verbose", "-v", action="store_true", help="Print detailed AI request/debug output")
    explain_parser.add_argument("--unstaged", action="store_true", help="Explain unstaged working-tree changes instead")
    explain_parser.add_argument("--allow-secrets", action="store_true", help="Skip the heuristic secret warning")
    files_parser = sub.add_parser("files", help="List files changed in the Git index or working tree")
    files_parser.add_argument("--unstaged", action="store_true", help="List unstaged changes")
    config_parser = sub.add_parser("config", help="View or update local Commitron settings")
    config_sub = config_parser.add_subparsers(dest="config_action", required=True)
    config_sub.add_parser("show", help="Show effective configuration (API keys are never stored)")
    config_sub.add_parser("path", help="Print the configuration file location")
    config_sub.add_parser("wizard", help="Interactively configure the AI provider")
    profile_parser = config_sub.add_parser("profile", help="Save and switch named provider profiles")
    profile_sub = profile_parser.add_subparsers(dest="profile_action", required=True)
    profile_sub.add_parser("list", help="List saved profiles")
    profile_save = profile_sub.add_parser("save", help="Save current settings as a profile")
    profile_save.add_argument("name")
    profile_use = profile_sub.add_parser("use", help="Apply a saved profile")
    profile_use.add_argument("name")
    profile_delete = profile_sub.add_parser("delete", help="Delete a saved profile")
    profile_delete.add_argument("name")
    set_parser = config_sub.add_parser("set", help="Set provider, model, or base_url")
    set_parser.add_argument("key", choices=["provider", "model", "base_url"])
    set_parser.add_argument("value")
    log_parser = sub.add_parser("history", help="Show recent commits")
    log_parser.add_argument("--verbose", "-v", action="store_true", help="Print detailed AI request/debug output")
    log_parser.add_argument("-n", "--limit", type=int, default=10)
    log_parser.add_argument("--analyze", action="store_true", help="Summarize recent commit history with AI")
    helper_parser = sub.add_parser("git-help", help="Explain a Git error and suggest safe diagnostic steps")
    helper_parser.add_argument("--verbose", "-v", action="store_true", help="Print detailed AI request/debug output")
    helper_parser.add_argument("--error", required=True, help="Paste the Git error message")
    helper_parser.add_argument("--context", default="", help="Optional command or situation context")
    branch_parser = sub.add_parser("branch", help="List, create, or switch branches")
    branch_parser.add_argument("--verbose", "-v", action="store_true", help="Print detailed AI request/debug output")
    branch_parser.add_argument("action", nargs="?", choices=["create", "switch", "suggest"])
    branch_parser.add_argument("name", nargs="?")
    branch_parser.add_argument("--description", "-d", help="Task description for an AI branch-name suggestion")

    split_parser = sub.add_parser("split", help="Suggest logical commit groups from staged files; does not stage or commit")
    split_parser.add_argument("--verbose", "-v", action="store_true", help="Print detailed AI request/debug output")
    split_parser.add_argument("--style", choices=["conventional", "gitmoji", "plain"], default="conventional")
    split_parser.add_argument("--allow-secrets", action="store_true", help="Skip the heuristic secret warning")
    split_parser.add_argument(
        "--hunks", action="store_true",
        help="Group individual hunks, not whole files, so one file can span several commits")
    split_parser.add_argument(
        "--apply", action="store_true",
        help="With --hunks: stage each group and commit it, in order (asks first)")

    convention_parser = sub.add_parser("convention", help="Manage repository-specific commit conventions")
    convention_sub = convention_parser.add_subparsers(dest="convention_action", required=True)
    convention_sub.add_parser("show", help="Show the current repository convention")
    convention_set = convention_sub.add_parser("set", help="Save commit-message guidance in .commitron.json")
    convention_set.add_argument("text", help="Project-specific commit-message instructions")
    convention_sub.add_parser("clear", help="Remove the repository-specific commit convention")
    return parser


def _commit_command(args: argparse.Namespace) -> int:
    if not 1 <= args.count <= 5:
        console.print("[red]--count must be between 1 and 5.[/red]")
        return 2
    diff = staged_diff()
    if not diff.strip():
        console.print("[yellow]No staged changes found. Stage only the files you intend to commit, then retry.[/yellow]")
        console.print("[dim]Commitron never runs 'git add .' automatically.[/dim]")
        return 1
    chunk_count = len(split_diff(diff))
    if chunk_count > MAX_DIFF_CHUNKS:
        console.print(Text(
            "Staged diff exceeds the safe processing limit ({} chunks; maximum {}). "
            "No diff content was sent. Split the changes into smaller commits.".format(
                chunk_count, MAX_DIFF_CHUNKS
            ), style="yellow"
        ))
        return 1
    if chunk_count > 1:
        console.print(Text(
            "Large diff: Commitron will analyze all {} chunks in separate AI requests, "
            "then combine their summaries. This may use more provider quota.".format(chunk_count),
            style="yellow"
        ))
        if not Confirm.ask("Send the complete staged diff for analysis?", default=False):
            return 1
    try:
        convention = load_project_convention(Path(repository_root()))
        warnings = find_secret_warnings(diff + "\n" + convention)
        if warnings and not args.allow_secrets:
            console.print(Panel("Possible sensitive content detected: " + ", ".join(warnings), title="Privacy warning", border_style="yellow"))
            console.print("[yellow]The staged diff and project convention may be sent to the configured AI provider.[/yellow]")
            if not Confirm.ask("Send this content anyway?", default=False):
                return 1
        with console.status("[bold green]Generating commit message options..."):
            options = generate_messages(diff, args.count, args.style, convention, verbose=bool(args.verbose))
    except AIError as exc:
        console.print(Text("AI error: " + str(exc), style="red"))
        return 1
    console.print(Panel(Text("\n".join("{}. {}".format(i, msg) for i, msg in enumerate(options, 1))), title="Suggested commit messages"))
    if args.yes:
        message = options[0]
    else:
        choices = [str(i) for i in range(1, len(options) + 1)] + ["e", "c"]
        choice = Prompt.ask("Choose a number, e to edit, or c to cancel", choices=choices, default="1")
        if choice == "c":
            console.print("Cancelled.")
            return 0
        message = Prompt.ask("Commit message") if choice == "e" else options[int(choice) - 1]
    if args.dry_run:
        console.print(Panel(Text(message), title="Dry run — no commit created", border_style="blue"))
        return 0
    if not args.yes and not Confirm.ask("Create commit with the selected message?", default=False):
        console.print("Cancelled.")
        return 0
    result = commit(message)
    if result.returncode:
        console.print(Text("Git commit failed: " + (result.stderr.strip() or result.stdout.strip()), style="red"))
        return result.returncode or 1
    console.print("[green]Commit created successfully.[/green]")
    if result.stdout.strip():
        console.print(Text(result.stdout.strip()))
    return 0


def _doctor_command() -> int:
    """Report environment health: Git, Python, config, credentials, provider reachability."""
    import platform
    from .providers import PROVIDER_KEY_VARS, DEFAULT_URLS

    issues = 0

    def check(label: str, ok: bool, detail: str) -> None:
        nonlocal issues
        if not ok:
            issues += 1
        status = Text("OK", style="green bold") if ok else Text("FAIL", style="red bold")
        console.print(Text.assemble(
            Text(label.ljust(24)), Text(" "), status, Text(" " + str(detail))))

    # Python version
    py_ok = sys.version_info >= (3, 11)
    check("Python", py_ok, "{} on {}".format(platform.python_version(), platform.system()))

    # Git executable + repository
    try:
        git_result = run_git("--version")
        check("Git", True, git_result.stdout.strip())
    except GitError as exc:
        check("Git", False, str(exc))
    try:
        ensure_repo()
        check("Repository", True, "inside a Git working tree")
    except GitError:
        check("Repository", False, "not inside a Git repository (run commitron from a repo)")

    # Configuration file
    try:
        cfg = load_config()
        check("Config", True, "{} / {} ({})".format(
            cfg["provider"], cfg["model"] or "default model", config_path()))
    except ValueError as exc:
        check("Config", False, str(exc))
        cfg = {"provider": "gemini"}

    # Credentials for the active provider
    provider = cfg.get("provider", "gemini")
    key_env = PROVIDER_KEY_VARS.get(provider, "")
    if provider == "ollama":
        credential_status("ollama")
        check("Credential", True, "ollama is local; no key required")
    elif key_env and os.environ.get(key_env, "").strip():
        check("Credential", True, "{} set in environment".format(key_env))
    else:
        saved = credential_status(provider) if provider in PROVIDER_ENV else "not configured"
        ok = saved == "saved in OS keychain"
        check("Credential", ok, "{}".format(saved))

    # Provider reachability (quick TCP connect test; never sends code)
    url = DEFAULT_URLS.get(provider, "")
    if url:
        try:
            import socket
            from urllib.parse import urlsplit
            parsed = urlsplit(url)
            host = parsed.hostname or ""
            port = parsed.port or (443 if parsed.scheme == "https" else 80)
            with socket.create_connection((host, port), timeout=5):
                check("Network", True, "{} reachable at {}:{}".format(provider, host, port))
        except OSError as exc:
            check("Network", False, "{} unreachable: {}".format(provider, exc))

    console.print()
    if issues:
        console.print(Text("{} check(s) failed. Fix them above, then re-run 'commitron doctor'.".format(issues), style="yellow"))
        return 1
    console.print(Text("All checks passed.", style="green"))
    return 0


def _models_command(args) -> int:
    """List the models the configured credential can use, and optionally save one."""
    from .providers import (PROVIDERS, DEFAULT_MODELS, PROVIDER_KEY_VARS, ProviderError,
                            create_provider)

    cfg = load_config()
    requested = (getattr(args, "provider", None) or "").strip().lower()
    provider = requested or cfg.get("provider", "gemini")
    if provider not in PROVIDERS:
        console.print(Text("Unknown provider '{}'. Choose one of: {}.".format(
            provider, ", ".join(sorted(PROVIDERS))), style="red"))
        return 1

    active = provider == cfg.get("provider")
    model = cfg.get("model", "") if active else ""
    base_url = cfg.get("base_url", "") if active else ""

    key_env = PROVIDER_KEY_VARS.get(provider, "")
    if key_env and not get_credential(provider):
        console.print(Text(
            "No {} API key found. Set {} or save one with 'commitron auth set {}'.".format(
                provider, key_env, provider), style="red"))
        return 1

    adapter = create_provider(provider, model, base_url)
    with console.status("Querying {} for available models...".format(provider), spinner="dots"):
        try:
            available = adapter.list_models()
        except ProviderError as exc:
            console.print(Text("Could not list models: {}".format(exc), style="red"))
            return 1

    if not available:
        console.print(Text("{} returned no models for this credential.".format(
            provider.title()), style="yellow"))
        return 1

    needle = (getattr(args, "filter_text", "") or "").strip().lower()
    shown = [name for name in available if needle in name.lower()] if needle else available
    if not shown:
        console.print(Text("No model matches '{}' ({} available).".format(
            getattr(args, "filter_text", ""), len(available)), style="yellow"))
        console.print(Text("Run 'commitron models' to see them all.", style="dim"))
        return 1

    current = (cfg.get("model", "") if active else "") or DEFAULT_MODELS.get(provider, "")
    default_model = DEFAULT_MODELS.get(provider, "")
    table = Table(title="{} models ({})".format(provider.title(), len(shown)),
                  header_style="bold", box=box.SIMPLE, show_edge=False, title_justify="left")
    table.add_column("#", justify="right", style="dim", width=4, no_wrap=True)
    table.add_column("Model", no_wrap=False)
    table.add_column("", width=10, no_wrap=True)
    for index, name in enumerate(shown, 1):
        if name == current:
            mark = Text("current", style="green bold")
        elif name == default_model:
            mark = Text("default", style="dim")
        else:
            mark = Text("")
        table.add_row(str(index), name, mark)
    console.print(table)

    if not getattr(args, "choose", False):
        console.print(Text(
            "Save one with 'commitron config set model <id>', or re-run with --set to pick here.",
            style="dim"))
        return 0

    if not sys.stdin.isatty():
        console.print(Text("--set needs an interactive terminal.", style="red"))
        return 1

    choice = Prompt.ask("Model number, or an exact model ID (blank to cancel)", default="").strip()
    if not choice:
        console.print(Text("Cancelled.", style="yellow"))
        return 0
    if choice.isdigit():
        index = int(choice)
        if not 1 <= index <= len(shown):
            console.print(Text("Out of range.", style="red"))
            return 1
        chosen = shown[index - 1]
    else:
        chosen = choice

    updated = dict(cfg)
    updated["provider"] = provider
    updated["model"] = chosen
    if not active:
        updated["base_url"] = ""
    save_config(updated)
    console.print(Text("Saved: provider {}, model {}.".format(provider, chosen), style="green"))
    return 0


def _hook_command(args) -> int:
    """Install, remove, or inspect the prepare-commit-msg hook."""
    from .hooks import HookError, describe, install, uninstall

    action = getattr(args, "hook_action", "status")
    try:
        if action == "install":
            path = install(style=(getattr(args, "style", "") or ""),
                           force=bool(getattr(args, "force", False)))
            console.print(Text("Hook installed: {}".format(path), style="green"))
            console.print(Text(
                "Your next 'git commit' fills in a message. You still review and save it; "
                "nothing is committed for you.", style="dim"))
            console.print(Text(
                "Skip it once with COMMITRON_HOOK_DISABLE=1 git commit ...", style="dim"))
            return 0
        if action == "uninstall":
            removed = uninstall()
            console.print(Text("Hook removed." if removed else "No Commitron hook was installed.",
                               style="green" if removed else "yellow"))
            return 0
        console.print(Text("prepare-commit-msg: " + describe()))
        return 0
    except HookError as exc:
        console.print(Text(str(exc), style="red"))
        return 1


def _prepare_commit_msg_command(args) -> int:
    """Write an AI message into the file Git is about to open in the editor.

    This runs inside `git commit`, so it must never prompt, never write to stdout
    in a way that breaks the editor, and never fail the commit. Every path
    returns 0 and leaves the message file untouched on any doubt.
    """
    from .ai import AIError, generate_messages
    from .hooks import HookError, disabled_by_environment, resolve_style

    def give_up(reason: str = "") -> int:
        if reason:
            print("commitron: {}".format(reason), file=sys.stderr)
        return 0

    if disabled_by_environment():
        return 0

    source = (getattr(args, "source", "") or "").strip()
    # Respect a message someone else already decided on:
    #   message  = -m / -F      -> the user typed it
    #   commit   = --amend / -c -> an existing message
    #   merge/squash            -> Git generated it from the merge
    #   template = -t           -> a supplied template
    if source in {"message", "commit", "merge", "squash", "template"}:
        return 0

    message_file = Path(getattr(args, "message_file", "") or "")
    if not message_file.name:
        return 0
    try:
        existing = message_file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return 0

    # Git seeds the file with comments; anything else means a message already exists.
    if any(line.strip() and not line.lstrip().startswith("#") for line in existing.splitlines()):
        return 0

    try:
        diff = staged_diff()
    except GitError:
        return 0
    if not diff.strip():
        return 0

    # Never transmit something that looks like a credential without a human
    # confirming it. The hook has nobody to ask, so it declines.
    if find_secret_warnings(diff):
        return give_up("staged changes may contain a secret; no message generated "
                       "(run 'commitron commit' to review it interactively)")

    try:
        style = resolve_style(getattr(args, "style", None))
    except HookError as exc:
        return give_up(str(exc))

    try:
        convention = load_project_convention(repository_root())
    except (GitError, OSError):
        convention = ""

    # Unlike the interactive command, a hook gives the user no chance to retry,
    # and a model occasionally returns something that fails style validation.
    # One immediate retry turns a wasted commit into a usable message.
    messages = []
    last_problem = ""
    for _attempt in range(2):
        try:
            messages = generate_messages(diff, 1, style=style, convention=convention, verbose=False)
        except AIError as exc:
            last_problem = str(exc)
            continue
        except Exception as exc:           # a hook must never break a commit
            return give_up("{}: {}".format(type(exc).__name__, exc))
        if messages and messages[0].strip():
            break
        last_problem = "the provider returned no usable message"

    if not messages or not messages[0].strip():
        return give_up(last_problem or "the provider returned no usable message")

    try:
        message_file.write_text(messages[0].strip() + "\n" + existing, encoding="utf-8")
    except OSError as exc:
        return give_up("could not write the message file: {}".format(exc))
    return 0


def _split_hunks_command(args) -> int:
    """Split the staged changes by hunk, and optionally apply the plan."""
    from .ai import suggest_hunk_commits
    from .hunks import (HunkError, apply_selection, attach_bases, parse_diff,
                        render_for_prompt, validate_round_trip)

    if not args.apply:
        console.print(Text(
            "Planning only. Hunk-level commits are written with --apply.", style="dim"))

    try:
        diff = staged_diff_with_context()
    except GitError as exc:
        console.print(Text("Git error: " + str(exc), style="red"))
        return 1
    if not diff.strip():
        console.print(Text("No staged changes found. Stage something first.", style="yellow"))
        return 1

    files, refused = parse_diff(diff)
    if refused:
        console.print(Panel(
            "\n".join("  - {} ({})".format(path, reason) for path, reason in refused),
            title="These paths cannot be split by hunk", border_style="yellow"))
        console.print(Text(
            "Unstage them first (git restore --staged <path>) and try again. Nothing was sent "
            "and nothing was staged.", style="yellow"))
        return 1
    if not files:
        console.print(Text("Nothing in the staged diff can be split by hunk.", style="yellow"))
        return 1

    try:
        attach_bases(files)
        validate_round_trip(files)
    except HunkError as exc:
        console.print(Text(str(exc), style="red"))
        return 1

    hunk_ids = [hunk.id for change in files for hunk in change.hunks]
    if len(hunk_ids) < 2:
        console.print(Text(
            "Only one hunk is staged, so there is nothing to separate. "
            "Use 'commitron commit'.", style="yellow"))
        return 1
    if len(hunk_ids) > 60:
        console.print(Text(
            "{} hunks is too many to group reliably. Narrow the staged changes.".format(
                len(hunk_ids)), style="yellow"))
        return 1

    convention = load_project_convention(Path(repository_root()))
    warnings = find_secret_warnings(diff + "\n" + convention)
    if warnings and not getattr(args, "allow_secrets", False):
        console.print(Panel("Possible sensitive content detected: " + ", ".join(warnings),
                            title="Privacy warning", border_style="yellow"))
        if not Confirm.ask("Send this content anyway?", default=False):
            return 1

    try:
        with console.status("[bold green]Grouping hunks into logical commits..."):
            groups = suggest_hunk_commits(
                render_for_prompt(files), hunk_ids, args.style, convention,
                verbose=bool(args.verbose))
    except AIError as exc:
        console.print(Text("AI error: " + str(exc), style="red"))
        return 1

    for index, group in enumerate(groups, 1):
        console.print(Panel(
            Text("Message: {}\nReason: {}\nHunks:\n{}".format(
                group["message"], group["reason"],
                "\n".join("  - " + item for item in group["hunks"]))),
            title="Commit {} of {}".format(index, len(groups))))

    if not args.apply:
        console.print(Text(
            "Plan only: the index was not touched. Re-run with --apply to stage and commit "
            "these groups in order.", style="yellow"))
        return 0

    if not sys.stdin.isatty():
        console.print(Text("--apply asks for confirmation and needs an interactive terminal.",
                           style="red"))
        return 1
    if not Confirm.ask(
            "Create {} commits from these hunks? Each is staged and committed in order.".format(
                len(groups)), default=False):
        console.print("Cancelled. The index was not changed.")
        return 0

    cumulative: set[str] = set()
    made: List[str] = []
    for index, group in enumerate(groups, 1):
        cumulative |= set(group["hunks"])
        try:
            apply_selection(files, cumulative)
        except (HunkError, GitError) as exc:
            console.print(Text("Stopped at commit {}: {}".format(index, exc), style="red"))
            console.print(Text(
                "{} commit(s) were created: {}".format(
                    len(made), ", ".join(made) or "none"), style="yellow"))
            return 1
        result = commit(str(group["message"]))
        if result.returncode:
            detail = result.stderr.strip() or result.stdout.strip()
            console.print(Text("Git commit failed: " + detail, style="red"))
            console.print(Text(
                "The index currently holds the staged hunks for commit {}. "
                "{} commit(s) were created: {}".format(
                    index, len(made), ", ".join(made) or "none"), style="yellow"))
            return 1
        made.append(str(group["message"]))
        console.print(Text("[{}/{}] {}".format(index, len(groups), group["message"]),
                           style="green"))

    console.print(Text("Created {} commit(s). The index matches the working tree.".format(
        len(made)), style="green"))
    return 0


def _manage_profiles_menu() -> int:
    """Interactively save, apply, and delete named provider profiles."""
    while True:
        console.print(Panel(Text("Manage provider profiles", style="bold"), title="AI profiles"))
        action = Prompt.ask(
            "Profile action",
            choices=["List", "Save current settings", "Apply profile", "Delete profile", "Back"],
            default="List",
        )
        if action == "Back":
            return 0
        if action == "List":
            profiles = list_profiles()
            if not profiles:
                console.print(Text("No saved profiles."))
            else:
                for name, values in sorted(profiles.items()):
                    endpoint = values["base_url"] or "provider default"
                    console.print(Text("{} — {} / {} ({})".format(
                        name, values["provider"], values["model"] or "default model", endpoint
                    )))
        elif action == "Save current settings":
            name = Prompt.ask("New profile name")
            if name in list_profiles() and not Confirm.ask(
                "Profile '{}' already exists. Overwrite it?".format(name), default=False
            ):
                console.print("Cancelled.")
                continue
            path = save_profile(name)
            console.print(Text("Saved profile '{}' to {}".format(name, path), style="green"))
        elif action == "Apply profile":
            profiles = list_profiles()
            if not profiles:
                console.print("No profiles to apply.")
                continue
            name = Prompt.ask("Profile to apply", choices=sorted(profiles))
            path = use_profile(name)
            console.print(Text("Applied profile '{}' from {}".format(name, path), style="green"))
        else:
            profiles = list_profiles()
            if not profiles:
                console.print("No profiles to delete.")
                continue
            name = Prompt.ask("Profile to delete", choices=sorted(profiles))
            if not Confirm.ask("Delete profile '{}' permanently?".format(name), default=False):
                console.print("Cancelled.")
                continue
            path = delete_profile(name)
            console.print(Text("Deleted profile '{}' from {}".format(name, path), style="green"))


def _interactive_menu() -> int:
    """Run a small keyboard-friendly command menu; actions remain explicit CLI commands."""
    actions = {
        "Status": ["status"],
        "Stage selected files": ["stage"],
        "Review staged diff": ["diff"],
        "Review unstaged diff": ["diff", "--unstaged"],
        "Smart commit": ["commit"],
        "Explain staged changes": ["explain"],
        "Commit history": ["history"],
        "AI settings": ["config", "wizard"],
        "API credentials": ["auth", "status"],
        "Manage AI profiles": "profiles",
        "Exit": None,
    }
    while True:
        console.print(Panel(Text("Choose a Git workflow or settings task", style="bold"), title="Commitron"))
        choice = Prompt.ask("Action", choices=list(actions), default="Status")
        command = actions[choice]
        if command is None:
            console.print("Goodbye.")
            return 0
        if command == "profiles":
            result = _manage_profiles_menu()
        else:
            result = main(command)
        if result not in (0,):
            console.print(Text("Action exited with status {}.".format(result), style="yellow"))
        if not Confirm.ask("Return to the menu?", default=True):
            return 0


def main(argv=None) -> int:
    parser = _parser()
    raw_args = list(sys.argv[1:] if argv is None else argv)
    # Derive the command list from the parser itself. A hardcoded copy silently
    # drifts every time a command is added: an unknown first token is folded into
    # `commit` and the new command then fails with "unrecognized arguments".
    known_commands = {
        choice
        for action in parser._actions
        if isinstance(action, argparse._SubParsersAction)
        for choice in action.choices
    }
    # Keep the original convenient default: options without a subcommand mean `commit`.
    if not raw_args:
        raw_args = ["commit"]
    elif raw_args[0] not in known_commands and raw_args[0] not in {"-h", "--help", "--version"}:
        raw_args.insert(0, "commit")
    args = parser.parse_args(raw_args)
    command = args.command or "commit"
    # --verbose also enables retry-visibility inside the provider layer.
    if getattr(args, "verbose", False):
        os.environ["COMMITRON_VERBOSE"] = "1"
    try:
        if command == "menu":
            return _interactive_menu()
        if command == "doctor":
            return _doctor_command()
        if command == "models":
            return _models_command(args)
        if command == "hook":
            return _hook_command(args)
        if command == "prepare-commit-msg":
            return _prepare_commit_msg_command(args)
        if command == "auth":
            if args.auth_action == "status":
                for provider in _auth_providers() + ["ollama"]:
                    console.print(Text("{}: {}".format(provider, credential_status(provider))))
            elif args.auth_action == "set":
                if not sys.stdin.isatty():
                    raise CredentialError("Run 'commitron auth set' from an interactive terminal so the API key is not echoed.")
                secret = getpass.getpass("{} API key (input hidden): ".format(args.provider.title()))
                set_credential(args.provider, secret)
                console.print(Text("{} credential saved to the OS keychain.".format(args.provider.title()), style="green"))
            else:
                if not Confirm.ask("Delete the saved {} credential from the OS keychain?".format(args.provider.title()), default=False):
                    console.print("Cancelled.")
                    return 0
                removed = delete_credential(args.provider)
                console.print(Text("Credential deleted." if removed else "No saved credential was found."))
            return 0
        if command == "config":
            if args.config_action == "show":
                config = load_config()
                config_text = "\n".join("{}: {}".format(k, v or "(provider default)") for k, v in config.items()) + "\nConfig file: " + str(config_path())
                console.print(Panel(Text(config_text), title="Commitron configuration"))
            elif args.config_action == "path":
                console.print(Text(str(config_path())))
            elif args.config_action == "set":
                path = save_config({args.key: args.value})
                console.print(Text("Saved {} to {}".format(args.key, path), style="green"))
            elif args.config_action == "wizard":
                current = load_config()
                provider = Prompt.ask("AI provider", choices=_auth_providers() + ["ollama"], default=current["provider"])
                model = Prompt.ask("Model (blank = provider default)", default=current["model"])
                base_url = Prompt.ask("Custom base URL (blank = provider default)", default=current["base_url"])
                path = save_config({"provider": provider, "model": model, "base_url": base_url})
                console.print(Text("Configuration saved to {}. API keys are not stored in config; use environment variables or the optional OS keychain.".format(path), style="green"))
            else:
                action = args.profile_action
                if action == "list":
                    profiles = list_profiles()
                    if not profiles:
                        console.print(Text("No saved profiles."))
                    else:
                        for name, values in sorted(profiles.items()):
                            console.print(Text("{} — {} / {}".format(name, values["provider"], values["model"] or "default model")))
                elif action == "save":
                    path = save_profile(args.name)
                    console.print(Text("Saved profile '{}' to {}".format(args.name, path), style="green"))
                elif action == "use":
                    path = use_profile(args.name)
                    console.print(Text("Applied profile '{}' from {}".format(args.name, path), style="green"))
                else:
                    if not Confirm.ask("Delete profile '{}' permanently?".format(args.name), default=False):
                        console.print("Cancelled.")
                        return 0
                    path = delete_profile(args.name)
                    console.print(Text("Deleted profile '{}' from {}".format(args.name, path), style="green"))
            return 0
        if command == "convention":
            ensure_repo()
            root = Path(repository_root())
            if args.convention_action == "show":
                value = load_project_convention(root)
                console.print(Text(value or "No repository-specific convention is configured."))
            elif args.convention_action == "set":
                path = save_project_convention(root, args.text)
                console.print(Text("Saved repository commit convention to {}".format(path), style="green"))
            else:
                path = save_project_convention(root, "")
                console.print(Text("Removed repository-specific commit convention from {}".format(path), style="green"))
            return 0
        ensure_repo()
        if command == "commit":
            return _commit_command(args)
        if command == "stage":
            changes = worktree_changes()
            if not changes:
                console.print(Text("Working tree is clean; there are no paths to stage."))
                return 0
            console.print(Panel(Text("Select only the paths you want in the next commit."), title="Interactive staging"))
            for index, item in enumerate(changes, 1):
                console.print(Text("{}. [{}] {}".format(index, item["status"], item["path"])))
            raw_selection = Prompt.ask("Enter comma-separated numbers, or c to cancel", default="c").strip()
            if raw_selection.lower() == "c":
                console.print("Cancelled. The Git index was not changed.")
                return 0
            try:
                selected_numbers = [int(part.strip()) for part in raw_selection.split(",")]
            except ValueError:
                console.print(Text("Invalid selection. Use comma-separated file numbers.", style="red"))
                return 2
            if not selected_numbers or len(set(selected_numbers)) != len(selected_numbers) or any(
                number < 1 or number > len(changes) for number in selected_numbers
            ):
                console.print(Text("Selection contains duplicate or out-of-range numbers.", style="red"))
                return 2
            selected = [changes[number - 1] for number in selected_numbers]
            console.print(Panel(Text("\n".join("[{}] {}".format(item["status"], item["path"]) for item in selected)), title="Paths to stage"))
            if not Confirm.ask("Stage exactly these {} path(s)?".format(len(selected)), default=False):
                console.print("Cancelled. The Git index was not changed.")
                return 0
            stage_paths([item["path"] for item in selected])
            console.print(Text("Staged {} selected path(s).".format(len(selected)), style="green"))
        elif command == "status":
            console.print(Text("Branch: " + current_branch(), style="bold"))
            console.print(Text(status_porcelain() or "Working tree clean"))
        elif command == "diff":
            if args.stat:
                output = diff_stat(staged=not args.unstaged)
            else:
                output = unstaged_diff() if args.unstaged else staged_diff()
            console.print(Text(output or "No matching diff."))
        elif command == "files":
            names = files_changed(staged=not args.unstaged)
            console.print(Text("\n".join(names) if names else "No changed tracked files."))
        elif command == "explain":
            diff = unstaged_diff() if args.unstaged else staged_diff()
            if not diff.strip():
                console.print("[yellow]No matching changes found.[/yellow]")
                return 1
            chunk_count = len(split_diff(diff))
            if chunk_count > MAX_DIFF_CHUNKS:
                console.print(Text(
                    "Diff exceeds the safe processing limit ({} chunks; maximum {}). "
                    "No diff content was sent. Narrow the changes and retry.".format(
                        chunk_count, MAX_DIFF_CHUNKS
                    ), style="yellow"
                ))
                return 1
            if chunk_count > 1:
                console.print(Text(
                    "Large diff: all {} chunks will be sent in separate AI requests; "
                    "this may use more provider quota.".format(chunk_count), style="yellow"
                ))
                if not Confirm.ask("Send the complete diff for analysis?", default=False):
                    return 1
            warnings = find_secret_warnings(diff)
            if warnings and not args.allow_secrets:
                console.print(Panel("Possible sensitive content detected: " + ", ".join(warnings), title="Privacy warning", border_style="yellow"))
                console.print("[yellow]This diff may be sent to the configured AI provider.[/yellow]")
                if not Confirm.ask("Send this diff anyway?", default=False):
                    return 1
            with console.status("[bold green]Analyzing changes..."):
                explanation = explain_changes(diff, verbose=bool(args.verbose))
            console.print(Panel(Text(explanation), title="Change explanation"))
        elif command == "history":
            if not 1 <= args.limit <= 100:
                parser.error("history --limit must be between 1 and 100")
            if args.analyze:
                entries = history_entries(args.limit)
                if not entries:
                    console.print(Text("No commits found."))
                    return 0
                payload = "\n".join(
                    "{} {} {}\n{}".format(item["hash"][:12], item["date"], item["subject"], item["body"])
                    for item in entries
                )
                warnings = find_secret_warnings(payload)
                if warnings:
                    console.print(Panel("Possible sensitive content detected: " + ", ".join(warnings), title="Privacy warning", border_style="yellow"))
                console.print(Text("Commit subjects and bodies will be sent to the configured AI provider."))
                if not Confirm.ask("Send the last {} commit records for analysis?".format(len(entries)), default=False):
                    console.print("Cancelled. No data was sent.")
                    return 0
                with console.status("[bold green]Analyzing commit history..."):
                    analysis = summarize_history(entries, verbose=bool(args.verbose))
                console.print(Panel(Text(analysis), title="Commit history analysis"))
            else:
                console.print(Text(history(args.limit) or "No commits found."))
        elif command == "git-help":
            warnings = find_secret_warnings(args.error + "\n" + args.context)
            if warnings:
                console.print(Panel("Possible sensitive content detected: " + ", ".join(warnings), title="Privacy warning", border_style="yellow"))
            console.print(Text("The supplied error and context will be sent to the configured AI provider."))
            if not Confirm.ask("Send this Git error for explanation?", default=False):
                console.print("Cancelled. No data was sent.")
                return 0
            with console.status("[bold green]Explaining Git error..."):
                explanation = explain_git_error(args.error, args.context, verbose=bool(args.verbose))
            console.print(Panel(Text(explanation), title="Git error explanation"))
        elif command == "branch":
            if args.action is None:
                console.print(Text(branches() or "No branches found."))
            elif args.action == "suggest":
                if not args.description:
                    parser.error("branch suggest requires --description")
                existing = branches().splitlines()
                if not Confirm.ask("Send the task description and existing branch names to the configured AI provider?", default=False):
                    console.print("Cancelled. No data was sent.")
                    return 0
                branch_context = args.description + "\n" + "\n".join(existing)
                warnings = find_secret_warnings(branch_context)
                if warnings:
                    console.print(Panel("Possible sensitive content detected: " + ", ".join(warnings), title="Privacy warning", border_style="yellow"))
                    if not Confirm.ask("Send this information anyway?", default=False):
                        return 1
                with console.status("[bold green]Generating branch-name suggestion..."):
                    suggestion = suggest_branch_name(args.description, existing, verbose=bool(args.verbose))
                console.print(Panel(Text(suggestion), title="Suggested branch name"))
                console.print(Text("Suggestion only: no branch was created. Review it before using it.", style="dim"))
            elif not args.name:
                parser.error("branch create/switch requires a branch name")
            elif args.action == "create":
                create_branch(args.name)
                console.print(Text("Created and switched to " + args.name, style="green"))
            else:
                switch_branch(args.name)
                console.print(Text("Switched to " + args.name, style="green"))
        elif command == "split":
            if getattr(args, "hunks", False):
                return _split_hunks_command(args)
            diff = staged_diff()
            changed = files_changed(staged=True)
            if len(changed) < 2 or not diff.strip():
                console.print(Text("Stage changes in at least two tracked files to request file-level logical commit suggestions.", style="yellow"))
                return 1
            chunk_count = len(split_diff(diff))
            if chunk_count > MAX_DIFF_CHUNKS:
                console.print(Text("Staged diff exceeds the safe processing limit. No diff content was sent.", style="yellow"))
                return 1
            if chunk_count > 1:
                console.print(Text("Large diff: all {} chunks will be analyzed; this may use more provider quota.".format(chunk_count), style="yellow"))
                if not Confirm.ask("Send the complete staged diff for logical grouping?", default=False):
                    return 1
            convention = load_project_convention(Path(repository_root()))
            warnings = find_secret_warnings(diff + "\n" + convention)
            if warnings and not args.allow_secrets:
                console.print(Panel("Possible sensitive content detected: " + ", ".join(warnings), title="Privacy warning", border_style="yellow"))
                console.print("[yellow]The staged diff and project convention may be sent to the configured AI provider.[/yellow]")
                if not Confirm.ask("Send this content anyway?", default=False):
                    return 1
            try:
                with console.status("[bold green]Analyzing staged files for logical commit groups..."):
                    groups = suggest_logical_commits(diff, changed, args.style, convention, verbose=bool(args.verbose))
            except AIError as exc:
                console.print(Text("AI error: " + str(exc), style="red"))
                return 1
            for index, group in enumerate(groups, 1):
                console.print(Panel(
                    Text("Message: {}\nReason: {}\nFiles:\n{}".format(
                        group["message"], group["reason"],
                        "\n".join("  - " + item for item in group["files"])
                    )), title="Suggested logical commit {}".format(index)
                ))
            console.print(Text("Suggestions only: no files were staged, unstaged, or committed. Review the groups and perform any staging manually.", style="yellow"))
        return 0
    except GitError as exc:
        console.print(Text("Git error: " + str(exc), style="red"))
        return 1
    except (AIError, CredentialError, ValueError) as exc:
        console.print(Text("Error: " + str(exc), style="red"))
        return 1
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted.[/yellow]")
        return 130
    except EOFError:
        console.print("\n[yellow]Input closed; no further action was taken.[/yellow]")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())