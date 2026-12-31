"""Tests for hunk-level splitting: parsing, reconstruction, and staging."""
import os
import subprocess

import pytest

from commitron import hunks
from commitron.hunks import HunkError

TWO_HUNKS = """diff --git a/mod.py b/mod.py
index 1111111..2222222 100644
--- a/mod.py
+++ b/mod.py
@@ -1,4 +1,4 @@ def a():
 def a():
-    return 1
+    return 100
 
@@ -20,4 +20,4 @@ def b():
 def b():
-    return 2
+    return 200
"""


def test_parse_splits_two_hunks_in_one_file():
    files, refused = hunks.parse_diff(TWO_HUNKS)
    assert refused == []
    assert len(files) == 1
    assert files[0].path == "mod.py"
    assert files[0].status == "modified"
    assert files[0].mode == "100644"
    assert len(files[0].hunks) == 2
    assert [h.id for h in files[0].hunks] == ["mod.py#1", "mod.py#2"]


def test_parse_records_hunk_ranges():
    files, _ = hunks.parse_diff(TWO_HUNKS)
    first, second = files[0].hunks
    assert (first.old_start, first.old_count) == (1, 4)
    assert (second.old_start, second.old_count) == (20, 4)
    assert first.added_lines == 1 and first.removed_lines == 1


def test_parse_marks_an_added_file():
    diff = """diff --git a/new.py b/new.py
new file mode 100644
--- /dev/null
+++ b/new.py
@@ -0,0 +1,2 @@
+one
+two
"""
    files, refused = hunks.parse_diff(diff)
    assert refused == []
    assert files[0].status == "added" and files[0].path == "new.py"


def test_parse_marks_a_deleted_file():
    diff = """diff --git a/gone.py b/gone.py
deleted file mode 100644
--- a/gone.py
+++ /dev/null
@@ -1,2 +0,0 @@
-one
-two
"""
    files, refused = hunks.parse_diff(diff)
    assert refused == []
    assert files[0].status == "deleted"


@pytest.mark.parametrize("marker,reason", [
    ("Binary files a/x and b/x differ", "binary"),
    ("GIT binary patch", "binary"),
    ("rename from old.py", "rename"),
    ("\\ No newline at end of file", "newline"),
])
def test_parse_refuses_what_it_cannot_split(marker, reason):
    diff = "diff --git a/x b/x\n" + marker + "\n--- a/x\n+++ b/x\n@@ -1 +1 @@\n-a\n+b\n"
    files, refused = hunks.parse_diff(diff)
    assert files == []
    assert refused and reason in refused[0][1]


def test_parse_refuses_a_symlink():
    diff = """diff --git a/link b/link
new file mode 120000
--- /dev/null
+++ b/link
@@ -0,0 +1 @@
+../target
"""
    files, refused = hunks.parse_diff(diff)
    assert files == []
    assert "symlink" in refused[0][1]


def test_parse_ignores_text_outside_a_diff():
    files, refused = hunks.parse_diff("not a diff at all\n")
    assert files == [] and refused == []


# ---------------------------------------------------------------------------
# Reconstruction
# ---------------------------------------------------------------------------
def _change_with_base(base_text, diff):
    files, _ = hunks.parse_diff(diff)
    files[0].base = base_text.split("\n")
    return files[0]


def test_reconstruct_all_hunks_reproduces_the_new_side():
    base = "def a():\n    return 1\n\nline\nline\nline\nline\nline\nline\nline\nline\n" \
           "line\nline\nline\nline\nline\nline\nline\nline\ndef b():\n    return 2\n"
    change = _change_with_base(base, TWO_HUNKS)
    text = hunks.reconstruct(change, change.hunk_ids())
    assert "return 100" in text and "return 200" in text


def test_reconstruct_a_subset_leaves_the_rest_at_base():
    base = "def a():\n    return 1\n\nline\nline\nline\nline\nline\nline\nline\nline\n" \
           "line\nline\nline\nline\nline\nline\nline\nline\ndef b():\n    return 2\n"
    change = _change_with_base(base, TWO_HUNKS)
    only_first = hunks.reconstruct(change, {"mod.py#1"})
    assert "return 100" in only_first
    assert "return 2" in only_first          # second hunk not applied
    assert "return 200" not in only_first

    only_second = hunks.reconstruct(change, {"mod.py#2"})
    assert "return 1" in only_second
    assert "return 200" in only_second


def test_reconstruct_handles_a_pure_insertion():
    diff = """diff --git a/f b/f
--- a/f
+++ b/f
@@ -1,2 +1,3 @@
 a
+b
 c
"""
    files, _ = hunks.parse_diff(diff)
    files[0].base = ["a", "c", ""]
    assert hunks.reconstruct(files[0], set()) == "a\nc\n"
    assert hunks.reconstruct(files[0], files[0].hunk_ids()) == "a\nb\nc\n"


def test_reconstruct_handles_a_pure_deletion():
    diff = """diff --git a/f b/f
--- a/f
+++ b/f
@@ -1,3 +1,2 @@
 a
-b
 c
"""
    files, _ = hunks.parse_diff(diff)
    files[0].base = ["a", "b", "c", ""]
    assert hunks.reconstruct(files[0], set()) == "a\nb\nc\n"
    assert hunks.reconstruct(files[0], files[0].hunk_ids()) == "a\nc\n"


# ---------------------------------------------------------------------------
# Real repositories
# ---------------------------------------------------------------------------
def git(cwd, *args, check=True):
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if check and proc.returncode:
        raise AssertionError(proc.stderr)
    return proc


class InRepo:
    def __init__(self, path):
        self.path = path
        self.old = None

    def __enter__(self):
        self.old = os.getcwd()
        os.chdir(self.path)
        return self.path

    def __exit__(self, *exc):
        os.chdir(self.old)


def repo_with_two_hunks(tmp_path):
    """A file whose staged change has two well-separated hunks."""
    git(tmp_path, "init")
    git(tmp_path, "config", "user.email", "t@example.com")
    git(tmp_path, "config", "user.name", "T")
    body = ["def a():", "    return 1", ""] + ["# filler {}".format(i) for i in range(20)] \
        + ["", "def b():", "    return 2", ""]
    path = tmp_path / "mod.py"
    path.write_text("\n".join(body), encoding="utf-8", newline="\n")
    git(tmp_path, "add", "mod.py")
    git(tmp_path, "commit", "-m", "chore: base")
    body[1] = "    return 100"
    body[24] = "# filler 20 changed"
    path.write_text("\n".join(body), encoding="utf-8", newline="\n")
    git(tmp_path, "add", "mod.py")
    return tmp_path


def load_plan():
    from commitron.git_ops import staged_diff_with_context

    files, refused = hunks.parse_diff(staged_diff_with_context())
    assert refused == []
    hunks.attach_bases(files)
    hunks.validate_round_trip(files)
    return files


def test_round_trip_passes_on_a_real_repository(tmp_path):
    repo_with_two_hunks(tmp_path)
    with InRepo(tmp_path):
        files = load_plan()
        assert len(files) == 1 and len(files[0].hunks) == 2


def test_round_trip_refuses_when_reconstruction_differs(tmp_path, monkeypatch):
    repo_with_two_hunks(tmp_path)
    with InRepo(tmp_path):
        files = load_plan()
        files[0].base = ["tampered"]
        with pytest.raises(HunkError) as excinfo:
            hunks.validate_round_trip(files)
        assert "did not reproduce" in str(excinfo.value)


def test_apply_selection_stages_only_the_selected_hunk(tmp_path):
    repo_with_two_hunks(tmp_path)
    with InRepo(tmp_path):
        files = load_plan()
        first = files[0].hunks[0].id
        hunks.apply_selection(files, {first})
        staged = git(tmp_path, "diff", "--cached", "--unified=0").stdout
        assert "return 100" in staged
        assert "filler 20 changed" not in staged


def test_apply_selection_parks_files_with_no_selected_hunks(tmp_path):
    """A file contributing nothing to this commit must fall back to its base.

    Otherwise its whole staged change rides along in the first commit.
    """
    repo_with_two_hunks(tmp_path)
    (tmp_path / "other.py").write_text("x = 1\n", encoding="utf-8", newline="\n")
    git(tmp_path, "add", "other.py")
    (tmp_path / "other.py").write_text("x = 2\n", encoding="utf-8", newline="\n")
    git(tmp_path, "add", "other.py")

    with InRepo(tmp_path):
        files = load_plan()
        assert len(files) == 2
        # Select only the first hunk belonging to mod.py.
        target = next(f for f in files if f.path == "mod.py")
        hunks.apply_selection(files, {target.hunks[0].id})
        staged = git(tmp_path, "diff", "--cached", "--stat").stdout
        assert "mod.py" in staged
        assert "other.py" not in staged       # untouched by this commit


def test_apply_selection_removes_a_fully_selected_deletion(tmp_path):
    git(tmp_path, "init")
    git(tmp_path, "config", "user.email", "t@example.com")
    git(tmp_path, "config", "user.name", "T")
    (tmp_path / "keep.txt").write_text("a\n", encoding="utf-8", newline="\n")
    (tmp_path / "drop.txt").write_text("gone\n", encoding="utf-8", newline="\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "chore: base")

    (tmp_path / "drop.txt").unlink()
    git(tmp_path, "add", "-A")

    with InRepo(tmp_path):
        files = load_plan()
        assert files[0].status == "deleted"
        hunks.apply_selection(files, files[0].hunk_ids())
        staged = git(tmp_path, "diff", "--cached", "--name-status").stdout
        assert staged.strip().startswith("D")


# ---------------------------------------------------------------------------
# Plan validation
# ---------------------------------------------------------------------------
def _plan(monkeypatch, payload):
    from commitron import ai

    def fake_generate(prompt, max_tokens, verbose=False):
        return payload(prompt)

    monkeypatch.setattr(ai, "_generate", fake_generate)
    return ai.suggest_hunk_commits("=== hunk a#1 ===\ntext", ["a#1", "a#2"], "conventional")


def test_suggest_rejects_duplicate_hunks(monkeypatch):
    from commitron.ai import AIError

    def payload(p):
        return '{"groups":[{"message":"x: one","reason":"r","hunks":["a#1"]},' \
                        '{"message":"x: two","reason":"r","hunks":["a#1","a#2"]}]}'
    with pytest.raises(AIError) as excinfo:
        _plan(monkeypatch, payload)
    assert "more than once" in str(excinfo.value)


def test_suggest_rejects_missing_hunks(monkeypatch):
    from commitron.ai import AIError

    def payload(p):
        return '{"groups":[{"message":"x: one","reason":"r","hunks":["a#1"]}]}'
    with pytest.raises(AIError) as excinfo:
        _plan(monkeypatch, payload)
    assert "unassigned" in str(excinfo.value) or "one change" in str(excinfo.value)


def test_suggest_rejects_unknown_hunk_ids(monkeypatch):
    from commitron.ai import AIError

    def payload(p):
        return '{"groups":[{"message":"x: one","reason":"r","hunks":["a#9"]},' \
                        '{"message":"x: two","reason":"r","hunks":["a#1","a#2"]}]}'
    with pytest.raises(AIError) as excinfo:
        _plan(monkeypatch, payload)
    assert "do not exist" in str(excinfo.value)


def test_suggest_rejects_a_single_group(monkeypatch):
    from commitron.ai import AIError

    def payload(p):
        return '{"groups":[{"message":"x: one","reason":"r","hunks":["a#1","a#2"]}]}'
    with pytest.raises(AIError) as excinfo:
        _plan(monkeypatch, payload)
    assert "one change" in str(excinfo.value)


def test_suggest_accepts_a_valid_two_group_plan(monkeypatch):
    def payload(p):
        return '{"groups":[{"message":"fix: one","reason":"r","hunks":["a#1"]},' \
                        '{"message":"fix: two","reason":"r","hunks":["a#2"]}]}'
    groups = _plan(monkeypatch, payload)
    assert [g["hunks"] for g in groups] == [["a#1"], ["a#2"]]


def test_suggest_needs_two_hunks():
    from commitron.ai import AIError

    with pytest.raises(AIError):
        __import__("commitron.ai", fromlist=["x"]).suggest_hunk_commits("text", ["a#1"])


# ---------------------------------------------------------------------------
# The command itself
# ---------------------------------------------------------------------------
class FakeTTY:
    def isatty(self):
        return True


def _cli_ready(monkeypatch, tmp_path):
    from commitron import cli

    monkeypatch.setattr(cli, "config_path", lambda: tmp_path / "config.json")
    monkeypatch.setattr(cli, "load_config",
                        lambda: {"provider": "ollama", "model": "", "base_url": ""})
    monkeypatch.setattr(cli.sys, "stdin", FakeTTY())
    return cli


def test_split_hunks_apply_creates_one_commit_per_group(tmp_path, monkeypatch, capsys):
    repo_with_two_hunks(tmp_path)
    cli = _cli_ready(monkeypatch, tmp_path)

    def fake_groups(hunk_text, ids, style, convention, verbose=False):
        assert len(ids) == 2
        return [{"message": "fix(a): return 100", "reason": "top", "hunks": [ids[0]]},
                {"message": "chore: rename the filler", "reason": "bottom", "hunks": [ids[1]]}]

    monkeypatch.setattr("commitron.ai.suggest_hunk_commits", fake_groups)
    monkeypatch.setattr(cli.Confirm, "ask", staticmethod(lambda *a, **k: True))

    with InRepo(tmp_path):
        assert cli.main(["split", "--hunks", "--apply"]) == 0

    log = git(tmp_path, "log", "--pretty=%s", "-3").stdout.splitlines()
    assert log[0] == "chore: rename the filler"
    assert log[1] == "fix(a): return 100"
    assert git(tmp_path, "status", "--porcelain").stdout.strip() == ""


def test_split_hunks_plan_does_not_touch_the_index(tmp_path, monkeypatch):
    repo_with_two_hunks(tmp_path)
    cli = _cli_ready(monkeypatch, tmp_path)
    before = git(tmp_path, "diff", "--cached", "--unified=0").stdout

    def fake_groups(hunk_text, ids, style, convention, verbose=False):
        return [{"message": "fix: a", "reason": "r", "hunks": [ids[0]]},
                {"message": "fix: b", "reason": "r", "hunks": [ids[1]]}]

    monkeypatch.setattr("commitron.ai.suggest_hunk_commits", fake_groups)

    with InRepo(tmp_path):
        assert cli.main(["split", "--hunks"]) == 0
        assert git(tmp_path, "diff", "--cached", "--unified=0").stdout == before


def test_split_hunks_stops_before_sending_when_a_path_cannot_be_split(tmp_path, monkeypatch, capsys):
    git(tmp_path, "init")
    git(tmp_path, "config", "user.email", "t@example.com")
    git(tmp_path, "config", "user.name", "T")
    (tmp_path / "blob.bin").write_bytes(bytes(range(256)) * 8)
    git(tmp_path, "add", "blob.bin")

    cli = _cli_ready(monkeypatch, tmp_path)
    monkeypatch.setattr("commitron.ai.suggest_hunk_commits",
                        lambda *a, **k: pytest.fail("nothing should be sent"))

    with InRepo(tmp_path):
        assert cli.main(["split", "--hunks"]) == 1
    # The console wraps long lines, so compare on collapsed whitespace.
    out = " ".join(capsys.readouterr().out.split())
    assert "cannot be split" in out
    assert "Nothing was sent and nothing was staged" in out


def test_split_hunks_needs_more_than_one_hunk(tmp_path, monkeypatch, capsys):
    git(tmp_path, "init")
    git(tmp_path, "config", "user.email", "t@example.com")
    git(tmp_path, "config", "user.name", "T")
    (tmp_path / "one.txt").write_text("a\n", encoding="utf-8", newline="\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "chore: base")
    (tmp_path / "one.txt").write_text("b\n", encoding="utf-8", newline="\n")
    git(tmp_path, "add", "one.txt")

    cli = _cli_ready(monkeypatch, tmp_path)
    with InRepo(tmp_path):
        assert cli.main(["split", "--hunks"]) == 1
    assert "Only one hunk" in capsys.readouterr().out


def test_split_hunks_apply_refuses_without_a_terminal(tmp_path, monkeypatch):
    repo_with_two_hunks(tmp_path)
    cli = _cli_ready(monkeypatch, tmp_path)

    class NoTTY:
        def isatty(self):
            return False

    monkeypatch.setattr(cli.sys, "stdin", NoTTY())

    def fake_groups(hunk_text, ids, style, convention, verbose=False):
        return [{"message": "fix: a", "reason": "r", "hunks": [ids[0]]},
                {"message": "fix: b", "reason": "r", "hunks": [ids[1]]}]

    monkeypatch.setattr("commitron.ai.suggest_hunk_commits", fake_groups)

    with InRepo(tmp_path):
        assert cli.main(["split", "--hunks", "--apply"]) == 1
    # No commit was created.
    assert len(git(tmp_path, "log", "--pretty=%s").stdout.splitlines()) == 1