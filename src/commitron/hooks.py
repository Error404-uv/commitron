"""Install and manage the ``prepare-commit-msg`` Git hook.

The hook lets Commitron write a message during a normal ``git commit``, so the
workflow does not change: stage, type ``git commit``, read the message Git shows
you, edit it if you want, save. Nothing is committed for you and nothing is
rewritten.

Two properties matter more than convenience here:

* A hook fires automatically, so it must never block or fail a commit. Every
  failure path in the hook script and in the command it calls exits 0.
* It must not leak content the user did not agree to send. A repository installs
  this deliberately, and the command still refuses to transmit a diff that looks
  like it contains a secret.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional

from .git_ops import GitError, repository_root, run_git

HOOK_NAME = "prepare-commit-msg"
MARKER = "# commitron-hook v1"
BACKUP_SUFFIX = ".pre-commitron"

_STYLES = ("conventional", "gitmoji", "plain")


class HookError(RuntimeError):
    """Raised when a hook cannot be installed or removed safely."""


def hooks_directory() -> Path:
    """Return the hooks directory Git actually uses for this repository.

    ``--git-common-dir`` resolves worktrees and submodules to the shared hooks
    directory, which is where Git looks. A subdirectory of the worktree would
    otherwise give a path relative to the wrong place.
    """
    try:
        result = run_git("rev-parse", "--git-common-dir")
    except GitError as exc:
        raise HookError("Not inside a Git repository: {}".format(exc)) from exc
    common = result.stdout.strip()
    if not common:
        raise HookError("Could not determine the Git directory for this repository.")
    base = Path(common)
    if not base.is_absolute():
        base = Path(repository_root()) / base
    return (base / "hooks").resolve()


def hook_path() -> Path:
    return hooks_directory() / HOOK_NAME


def is_installed() -> bool:
    """True when our hook is present, even if a user has edited the body."""
    path = hook_path()
    try:
        return MARKER in path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False


def foreign_hook_exists() -> bool:
    """True when a hook exists that Commitron did not write."""
    path = hook_path()
    if not path.exists():
        return False
    return not is_installed()


def hook_script(style: str = "", interpreter: str = "") -> str:
    """Return the POSIX sh body. Git for Windows ships sh, so this is portable.

    The interpreter is baked in at install time. Guessing with ``command -v``
    fails in the common case: a virtualenv puts ``commitron`` on the interactive
    PATH but not necessarily on the one Git gives a hook, so the hook silently
    found a system Python without Commitron importable and did nothing.
    """
    style_line = ""
    if style:
        if style not in _STYLES:
            raise HookError("Unknown style '{}'. Choose one of: {}.".format(
                style, ", ".join(_STYLES)))
        style_line = 'COMMITRON_HOOK_STYLE="{}"\nexport COMMITRON_HOOK_STYLE\n'.format(style)

    baked = ""
    if interpreter:
        # sh treats backslashes as escapes, so a Windows path must use forward slashes.
        quoted = interpreter.replace("\\", "/").replace('"', '\\"')
        baked = (
            'COMMITRON_PY="{path}"\n'
            'if [ -x "$COMMITRON_PY" ]; then\n'
            '    "$COMMITRON_PY" -m commitron prepare-commit-msg "$@" >/dev/null || true\n'
            '    exit 0\n'
            'fi\n'
        ).format(path=quoted)

    return """#!/bin/sh
{marker}
# Installed by `commitron hook install`. Remove with `commitron hook uninstall`.
# Disable for one command with: COMMITRON_HOOK_DISABLE=1 git commit ...
[ "$COMMITRON_HOOK_DISABLE" = "1" ] && exit 0
{style_line}{baked}
# Fallbacks for when the recorded interpreter has moved or been removed.
if command -v commitron >/dev/null 2>&1; then
    commitron prepare-commit-msg "$@" >/dev/null || true
elif command -v python3 >/dev/null 2>&1; then
    python3 -m commitron prepare-commit-msg "$@" >/dev/null || true
elif command -v python >/dev/null 2>&1; then
    python -m commitron prepare-commit-msg "$@" >/dev/null || true
fi
exit 0
""".format(marker=MARKER, style_line=style_line, baked=baked)


def install(style: str = "", force: bool = False) -> Path:
    """Write the hook, refusing to clobber a hook Commitron did not create."""
    path = hook_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    if foreign_hook_exists() and not force:
        raise HookError(
            "A {name} hook already exists and was not written by Commitron. "
            "Re-run with --force to back it up to {name}{suffix} and replace it.".format(
                name=HOOK_NAME, suffix=BACKUP_SUFFIX))

    if foreign_hook_exists() and force:
        backup = path.with_name(path.name + BACKUP_SUFFIX)
        backup.write_text(path.read_text(encoding="utf-8", errors="replace"), encoding="utf-8")
        _make_executable(backup)

    path.write_text(hook_script(style, interpreter=sys.executable), encoding="utf-8", newline="\n")
    _make_executable(path)
    return path


def uninstall() -> bool:
    """Remove our hook. Returns False when there was nothing of ours to remove."""
    path = hook_path()
    if not is_installed():
        return False
    try:
        path.unlink()
    except OSError as exc:
        raise HookError("Could not remove {}: {}".format(path, exc)) from exc

    backup = path.with_name(path.name + BACKUP_SUFFIX)
    if backup.exists():
        backup.replace(path)
        _make_executable(path)
    return True


def _make_executable(path: Path) -> None:
    """chmod +x; on Windows Git honours the executable bit from core.fileMode."""
    try:
        mode = path.stat().st_mode
        path.chmod(mode | 0o111)
    except OSError:
        # A filesystem without a POSIX mode (or a locked file) is not fatal: Git
        # for Windows runs hooks regardless, and the failure is reported upstream.
        pass


def describe() -> str:
    """One-line state summary for `commitron hook status`."""
    path = hook_path()
    if is_installed():
        style = ""
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        for candidate in _STYLES:
            if 'COMMITRON_HOOK_STYLE="{}"'.format(candidate) in text:
                style = candidate
                break
        return "installed at {} (style: {})".format(path, style or "configured default")
    if foreign_hook_exists():
        return "not installed; {} already exists and belongs to something else".format(path)
    return "not installed"


def disabled_by_environment() -> bool:
    return os.environ.get("COMMITRON_HOOK_DISABLE", "").strip() == "1"


def resolve_style(explicit: Optional[str]) -> str:
    """Style for a hook-generated message: flag, then env, then config."""
    for candidate in (explicit, os.environ.get("COMMITRON_HOOK_STYLE")):
        if candidate and candidate.strip():
            value = candidate.strip().lower()
            if value not in _STYLES:
                raise HookError("Unknown style '{}'. Choose one of: {}.".format(
                    value, ", ".join(_STYLES)))
            return value
    return "conventional"