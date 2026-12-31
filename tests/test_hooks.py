"""Tests for the prepare-commit-msg hook: installation and what it will write."""
import os
import subprocess

import pytest

from commitron import hooks
from commitron.hooks import HookError


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def make_repo(tmp_path):
    git(tmp_path, "init")
    git(tmp_path, "config", "user.email", "test@example.com")
    git(tmp_path, "config", "user.name", "Test")
    return tmp_path


class InRepo:
    """Run inside the temporary repository, restoring the previous directory."""

    def __init__(self, path):
        self.path = path
        self.old = None

    def __enter__(self):
        self.old = os.getcwd()
        os.chdir(self.path)
        return self.path

    def __exit__(self, *exc):
        os.chdir(self.old)


# ---------------------------------------------------------------------------
# Script generation
# ---------------------------------------------------------------------------
def test_hook_script_bakes_in_the_interpreter():
    """PATH inside a Git hook is not the interactive PATH, so guessing fails."""
    script = hooks.hook_script(interpreter=r"C:\venv\Scripts\python.exe")
    assert 'COMMITRON_PY="C:/venv/Scripts/python.exe"' in script   # sh-safe separators
    assert '-m commitron prepare-commit-msg "$@"' in script
    assert "exit 0" in script


def test_hook_script_falls_back_when_no_interpreter_is_baked():
    script = hooks.hook_script()
    assert "COMMITRON_PY" not in script
    assert "command -v commitron" in script and "python3" in script


def test_hook_script_records_the_style():
    script = hooks.hook_script(style="gitmoji")
    assert 'COMMITRON_HOOK_STYLE="gitmoji"' in script
    assert "export COMMITRON_HOOK_STYLE" in script


def test_hook_script_rejects_an_unknown_style():
    with pytest.raises(HookError):
        hooks.hook_script(style="shouty")


def test_hook_script_can_be_disabled_from_the_environment():
    assert 'COMMITRON_HOOK_DISABLE" = "1" ] && exit 0' in hooks.hook_script()


def test_hook_script_never_fails_a_commit():
    """Every invocation is guarded, so a provider outage cannot block `git commit`."""
    script = hooks.hook_script(interpreter="/usr/bin/python3")
    assert script.rstrip().endswith("exit 0")
    assert script.count("|| true") >= 4


# ---------------------------------------------------------------------------
# Install / uninstall
# ---------------------------------------------------------------------------
def test_install_writes_an_executable_hook(tmp_path):
    repo = make_repo(tmp_path)
    with InRepo(repo):
        path = hooks.install()
        assert path.exists()
        assert hooks.is_installed()
        assert hooks.is_installed() is True
        assert os.access(path, os.X_OK) or os.name == "nt"
        assert hooks.MARKER in path.read_text(encoding="utf-8")


def test_install_refuses_to_clobber_a_foreign_hook(tmp_path):
    repo = make_repo(tmp_path)
    with InRepo(repo):
        target = hooks.hook_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("#!/bin/sh\necho someone else's hook\n", encoding="utf-8")

        with pytest.raises(HookError) as excinfo:
            hooks.install()
        assert "--force" in str(excinfo.value)
        assert "someone else" in target.read_text(encoding="utf-8")


def test_install_force_backs_up_a_foreign_hook(tmp_path):
    repo = make_repo(tmp_path)
    with InRepo(repo):
        target = hooks.hook_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("#!/bin/sh\necho theirs\n", encoding="utf-8")

        hooks.install(force=True)
        backup = target.with_name(target.name + hooks.BACKUP_SUFFIX)
        assert backup.exists() and "theirs" in backup.read_text(encoding="utf-8")
        assert hooks.is_installed()


def test_uninstall_restores_a_backup(tmp_path):
    repo = make_repo(tmp_path)
    with InRepo(repo):
        target = hooks.hook_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("#!/bin/sh\necho theirs\n", encoding="utf-8")
        hooks.install(force=True)

        assert hooks.uninstall() is True
        assert not hooks.is_installed()
        assert "theirs" in target.read_text(encoding="utf-8")


def test_uninstall_reports_nothing_to_remove(tmp_path):
    repo = make_repo(tmp_path)
    with InRepo(repo):
        assert hooks.uninstall() is False


def test_describe_reports_each_state(tmp_path):
    repo = make_repo(tmp_path)
    with InRepo(repo):
        assert "not installed" in hooks.describe()

        target = hooks.hook_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("#!/bin/sh\necho theirs\n", encoding="utf-8")
        assert "belongs to something else" in hooks.describe()

        hooks.install(style="plain", force=True)
        state = hooks.describe()
        assert "installed" in state and "plain" in state


def test_hooks_directory_is_inside_the_repository(tmp_path):
    repo = make_repo(tmp_path)
    with InRepo(repo):
        assert hooks.hooks_directory() == (repo / ".git" / "hooks").resolve()


# ---------------------------------------------------------------------------
# prepare-commit-msg behaviour
# ---------------------------------------------------------------------------
def _prepare(monkeypatch, tmp_path, message, source="", style=None):
    from commitron import cli

    target = tmp_path / "COMMIT_EDITMSG"
    target.write_text(message, encoding="utf-8")
    args = type("A", (), {"message_file": str(target), "source": source,
                          "sha": "", "style": style})()
    return cli, target, args


def test_prepare_commit_msg_writes_the_message(monkeypatch, tmp_path):
    cli, target, args = _prepare(monkeypatch, tmp_path, "\n# Please enter the message\n")
    monkeypatch.setattr(cli, "staged_diff", lambda: "diff --git a/x b/x\n+hello\n")
    monkeypatch.setattr(cli, "load_project_convention", lambda root: "")
    monkeypatch.setattr("commitron.ai.generate_messages",
                        lambda diff, count, style, convention, verbose: ["feat: add hello"])

    assert cli._prepare_commit_msg_command(args) == 0
    written = target.read_text(encoding="utf-8")
    assert written.startswith("feat: add hello")
    assert "# Please enter the message" in written        # Git's comment block survives


@pytest.mark.parametrize("source", ["message", "commit", "merge", "squash", "template"])
def test_prepare_commit_msg_respects_existing_messages(monkeypatch, tmp_path, source):
    cli, target, args = _prepare(monkeypatch, tmp_path, "", source=source)
    called = {"n": 0}
    monkeypatch.setattr(cli, "staged_diff", lambda: called.__setitem__("n", 1) or "")

    assert cli._prepare_commit_msg_command(args) == 0
    assert called["n"] == 0                                # never even reads the diff


def test_prepare_commit_msg_leaves_a_written_message_alone(monkeypatch, tmp_path):
    cli, target, args = _prepare(monkeypatch, tmp_path, "fix: already written\n")
    monkeypatch.setattr(cli, "staged_diff", lambda: pytest.fail("must not ask the provider"))

    assert cli._prepare_commit_msg_command(args) == 0
    assert target.read_text(encoding="utf-8") == "fix: already written\n"


def _fake_secret():
    """Assembled at runtime so no secret-shaped literal sits in this file."""
    return "sk_" + "live_" + "abcdef1234567890"


def test_prepare_commit_msg_refuses_to_send_a_secret(monkeypatch, tmp_path, capsys):
    cli, target, args = _prepare(monkeypatch, tmp_path, "")
    parts = ["diff --git a/c b/c", '+STRIPE = "' + _fake_secret() + '"', ""]
    diff = chr(10).join(parts)
    monkeypatch.setattr(cli, "staged_diff", lambda: diff)
    monkeypatch.setattr("commitron.ai.generate_messages",
                        lambda *a, **k: pytest.fail("a secret must not be transmitted"))

    assert cli._prepare_commit_msg_command(args) == 0
    assert "secret" in capsys.readouterr().err
    assert target.read_text(encoding="utf-8") == ""


def test_prepare_commit_msg_survives_a_provider_failure(monkeypatch, tmp_path, capsys):
    from commitron.ai import AIError

    cli, target, args = _prepare(monkeypatch, tmp_path, "")
    monkeypatch.setattr(cli, "staged_diff", lambda: "diff --git a/x b/x\n+hello\n")
    monkeypatch.setattr(cli, "load_project_convention", lambda root: "")

    def boom(*a, **k):
        raise AIError("AI request failed after 3 attempts: timeout")

    monkeypatch.setattr("commitron.ai.generate_messages", boom)

    assert cli._prepare_commit_msg_command(args) == 0      # never raises
    assert "timeout" in capsys.readouterr().err
    assert target.read_text(encoding="utf-8") == ""


def test_prepare_commit_msg_survives_an_unexpected_exception(monkeypatch, tmp_path):
    cli, target, args = _prepare(monkeypatch, tmp_path, "")
    monkeypatch.setattr(cli, "staged_diff", lambda: "diff --git a/x b/x\n+hello\n")
    monkeypatch.setattr(cli, "load_project_convention", lambda root: "")
    monkeypatch.setattr("commitron.ai.generate_messages",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))

    assert cli._prepare_commit_msg_command(args) == 0


def test_prepare_commit_msg_honours_the_disable_variable(monkeypatch, tmp_path):
    monkeypatch.setenv("COMMITRON_HOOK_DISABLE", "1")
    cli, target, args = _prepare(monkeypatch, tmp_path, "")
    monkeypatch.setattr(cli, "staged_diff", lambda: pytest.fail("must stay disabled"))

    assert cli._prepare_commit_msg_command(args) == 0


def test_prepare_commit_msg_skips_an_empty_diff(monkeypatch, tmp_path):
    cli, target, args = _prepare(monkeypatch, tmp_path, "")
    monkeypatch.setattr(cli, "staged_diff", lambda: "   \n")

    assert cli._prepare_commit_msg_command(args) == 0
    assert target.read_text(encoding="utf-8") == ""


def test_prepare_commit_msg_uses_the_recorded_style(monkeypatch, tmp_path):
    monkeypatch.setenv("COMMITRON_HOOK_STYLE", "gitmoji")
    cli, target, args = _prepare(monkeypatch, tmp_path, "")
    monkeypatch.setattr(cli, "staged_diff", lambda: "diff --git a/x b/x\n+hello\n")
    monkeypatch.setattr(cli, "load_project_convention", lambda root: "")

    seen = {}
    monkeypatch.setattr("commitron.ai.generate_messages",
                        lambda diff, count, style, convention, verbose: seen.update(style=style) or ["✨ hi"])

    assert cli._prepare_commit_msg_command(args) == 0
    assert seen["style"] == "gitmoji"


def test_prepare_commit_msg_rejects_a_bad_style_without_raising(monkeypatch, tmp_path, capsys):
    cli, target, args = _prepare(monkeypatch, tmp_path, "", style="shouty")
    monkeypatch.setattr(cli, "staged_diff", lambda: "diff --git a/x b/x\n+hello\n")

    assert cli._prepare_commit_msg_command(args) == 0
    assert "Unknown style" in capsys.readouterr().err


def test_prepare_commit_msg_retries_once_before_giving_up(monkeypatch, tmp_path, capsys):
    """A hook cannot ask the user to try again, so one retry happens for it."""
    from commitron.ai import AIError

    cli, target, args = _prepare(monkeypatch, tmp_path, "")
    monkeypatch.setattr(cli, "staged_diff", lambda: "diff --git a/x b/x\n+hello\n")
    monkeypatch.setattr(cli, "load_project_convention", lambda root: "")

    calls = {"n": 0}

    def flaky(*a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            raise AIError("The AI provider returned 0 valid messages")
        return ["feat: recovered on retry"]

    monkeypatch.setattr("commitron.ai.generate_messages", flaky)

    assert cli._prepare_commit_msg_command(args) == 0
    assert calls["n"] == 2
    assert target.read_text(encoding="utf-8").startswith("feat: recovered on retry")


def test_prepare_commit_msg_gives_up_after_two_failures(monkeypatch, tmp_path, capsys):
    from commitron.ai import AIError

    cli, target, args = _prepare(monkeypatch, tmp_path, "")
    monkeypatch.setattr(cli, "staged_diff", lambda: "diff --git a/x b/x\n+hello\n")
    monkeypatch.setattr(cli, "load_project_convention", lambda root: "")

    calls = {"n": 0}

    def always_fails(*a, **k):
        calls["n"] += 1
        raise AIError("AI request failed after 3 attempts: timeout")

    monkeypatch.setattr("commitron.ai.generate_messages", always_fails)

    assert cli._prepare_commit_msg_command(args) == 0
    assert calls["n"] == 2                                # bounded, not a loop
    assert "timeout" in capsys.readouterr().err
    assert target.read_text(encoding="utf-8") == ""
