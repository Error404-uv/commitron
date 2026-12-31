"""Split a staged diff into hunks, reconstruct subsets, and stage them.

The interesting problem is not parsing a diff. It is producing a file whose
content is exactly "the base plus some of the hunks" and getting that into the
index without corrupting anything. Two decisions follow from that:

* **Reconstruction, not patch application.** ``git apply --cached`` needs the line
  numbers in a hunk header to match the *current* index. They stop matching as
  soon as an earlier commit consumed neighbouring hunks, so applying a plan in
  several steps would drift. Rebuilding the content from the original base and
  writing it as a blob sidesteps line arithmetic entirely.
* **A byte-level round trip before anything is staged.** Reconstructing *all*
  hunks must reproduce the blob that is already in the index. If it does not, the
  model of the diff is wrong — wrong hunk arithmetic, an encoding the readers
  mangled, a file type we should not touch — and the tool refuses instead of
  writing a plausible-looking but subtly wrong tree.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Sequence, Set, Tuple

from .git_ops import (GitError, hash_blob, head_exists, index_blob_id, run_git,
                      set_index_blob)

HUNK_HEADER = re.compile(
    r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)$")

# Files we will not split by hunk, with the reason shown to the user.
_UNSAFE_MARKERS = (
    ("GIT binary patch", "binary content"),
    ("Binary files", "binary content"),
    ("rename from", "a rename"),
    ("rename to", "a rename"),
    ("similarity index", "a rename"),
    ("copy from", "a copy"),
    ("copy to", "a copy"),
    ("\\ No newline at end of file", "a file without a trailing newline"),
)


class HunkError(RuntimeError):
    """Raised when a diff cannot be split safely, or a plan cannot be applied."""


@dataclass(frozen=True)
class Hunk:
    """One ``@@`` block. ``id`` is what a plan refers to."""

    id: str
    path: str
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    section: str
    body: Tuple[str, ...]

    @property
    def added_lines(self) -> int:
        return sum(1 for line in self.body if line.startswith("+"))

    @property
    def removed_lines(self) -> int:
        return sum(1 for line in self.body if line.startswith("-"))


@dataclass
class FileChange:
    """A single file's staged change, already decomposed into hunks."""

    path: str
    status: str                 # "modified" | "added" | "deleted"
    mode: str
    hunks: List[Hunk] = field(default_factory=list)
    base: List[str] = field(default_factory=list)

    def hunk_ids(self) -> Set[str]:
        return {hunk.id for hunk in self.hunks}


def parse_diff(diff_text: str) -> Tuple[List[FileChange], List[Tuple[str, str]]]:
    """Split a unified diff into files and hunks.

    Returns ``(files, refused)`` where ``refused`` is ``[(path, reason)]`` for
    paths that must not be split by hunk. Nothing here touches Git, so it is
    testable on a string.
    """
    files: List[FileChange] = []
    refused: List[Tuple[str, str]] = []

    blocks: List[List[str]] = []
    current: List[str] | None = None
    for line in diff_text.split("\n"):
        if line.startswith("diff --git "):
            if current is not None:
                blocks.append(current)
            current = [line]
        elif current is not None:
            current.append(line)
    if current is not None:
        blocks.append(current)

    for block in blocks:
        parsed, reason, path = _parse_block(block)
        if parsed is None:
            refused.append((path or "<unknown>", reason or "unsupported change"))
        else:
            files.append(parsed)
    return files, refused


def _parse_block(block: Sequence[str]) -> Tuple[FileChange | None, str, str]:
    path = ""
    status = "modified"
    mode = "100644"

    for line in block:
        for marker, reason in _UNSAFE_MARKERS:
            if marker in line:
                return None, reason, path or _path_from_headers(block)
        if line.startswith('"') or "\\303" in line or "\\" in line.split(" ")[0]:
            # Git quotes paths containing unusual bytes; those need a different
            # reader than a plain split, so refuse rather than guess.
            if line.startswith("diff --git \"") or line.startswith('"'):
                return None, "a path Git had to quote", path or "<quoted path>"

    if "old mode" in "\n".join(block) and "new mode" in "\n".join(block):
        return None, "a file mode change", _path_from_headers(block)

    minus = next((line for line in block if line.startswith("--- ")), None)
    plus = next((line for line in block if line.startswith("+++ ")), None)
    if plus is None:
        return None, "a malformed diff header", _path_from_headers(block)

    if plus.startswith("+++ /dev/null"):
        status = "deleted"
        path = _strip_prefix(minus[4:]) if minus else ""
    else:
        path = _strip_prefix(plus[4:])
        if minus and minus.startswith("--- /dev/null"):
            status = "added"

    if not path:
        return None, "a path that could not be read", _path_from_headers(block)

    for line in block:
        if line.startswith("new file mode "):
            mode = line.split()[-1]
        elif line.startswith("deleted file mode "):
            mode = line.split()[-1]
        elif line.startswith("index ") and len(line.split()) == 3:
            mode = line.split()[-1]

    if mode in {"120000", "160000"}:
        return None, "a symlink or submodule", path

    hunks: List[Hunk] = []
    index = 0
    i = 0
    while i < len(block):
        match = HUNK_HEADER.match(block[i])
        if not match:
            i += 1
            continue
        old_start = int(match.group(1))
        old_count = int(match.group(2)) if match.group(2) is not None else 1
        new_start = int(match.group(3))
        new_count = int(match.group(4)) if match.group(4) is not None else 1
        section = match.group(5)
        body: List[str] = []
        i += 1
        while i < len(block) and block[i][:1] in {" ", "+", "-", "\\"} and not block[i].startswith("diff --git"):
            body.append(block[i])
            i += 1
        index += 1
        hunks.append(Hunk(
            id="{}#{}".format(path, index), path=path,
            old_start=old_start, old_count=old_count,
            new_start=new_start, new_count=new_count,
            section=section, body=tuple(body),
        ))

    if not hunks:
        return None, "no hunks", path
    return FileChange(path=path, status=status, mode=mode, hunks=hunks), "", path


def _strip_prefix(raw: str) -> str:
    value = raw.strip()
    if value.startswith(("a/", "b/")):
        return value[2:]
    return value


def _path_from_headers(block: Sequence[str]) -> str:
    for line in block:
        if line.startswith("+++ ") and not line.startswith("+++ /dev/null"):
            return _strip_prefix(line[4:])
        if line.startswith("--- ") and not line.startswith("--- /dev/null"):
            return _strip_prefix(line[4:])
    return ""


def attach_bases(files: Iterable[FileChange]) -> None:
    """Load each file's pre-image from HEAD, in place."""
    from .git_ops import blob_at

    have_head = head_exists()
    for change in files:
        if change.status == "added" or not have_head:
            change.base = [""]
            continue
        try:
            text = blob_at("HEAD:{}".format(change.path))
        except GitError as exc:
            raise HunkError("Could not read the committed version of {}: {}".format(
                change.path, exc)) from exc
        change.base = text.split("\n")


def _new_side(body: Sequence[str]) -> List[str]:
    out: List[str] = []
    for line in body:
        if not line:
            continue
        prefix, rest = line[0], line[1:]
        if prefix == " " or prefix == "+":
            out.append(rest)
        elif prefix == "\\":
            continue
        # "-" lines are dropped: they are the old side.
    return out


def reconstruct(change: FileChange, selected: Set[str]) -> str:
    """Return the file content produced by applying only ``selected`` hunks."""
    out: List[str] = []
    cursor = 0
    base = list(change.base)
    for hunk in change.hunks:
        start = hunk.old_start - 1 if hunk.old_count else hunk.old_start
        if start > cursor:
            out.extend(base[cursor:start])
        if hunk.id in selected:
            out.extend(_new_side(hunk.body))
        else:
            out.extend(base[start:start + hunk.old_count])
        cursor = start + hunk.old_count
    out.extend(base[cursor:])
    return "\n".join(out)


def validate_round_trip(files: Sequence[FileChange]) -> None:
    """Reconstruct every file completely and compare with the index blob.

    This is the safety gate. Comparison is by object id, so it also catches an
    encoding mismatch that a text comparison would hide.
    """
    for change in files:
        text = reconstruct(change, change.hunk_ids())
        if change.status == "deleted":
            # A fully staged deletion leaves no index entry to compare against;
            # the correct reconstruction is emptiness.
            if text.strip():
                raise HunkError(
                    "Refusing to split {}: the staged deletion did not rebuild to an "
                    "empty file. Nothing was staged.".format(change.path))
            continue
        expected = index_blob_id(change.path)
        actual = hash_blob(text)
        if actual != expected:
            raise HunkError(
                "Refusing to split {}: rebuilding it from its hunks did not "
                "reproduce the staged content ({} != {}). Nothing was staged.".format(
                    change.path, actual[:12], expected[:12]))


def apply_selection(files: Sequence[FileChange], selected: Set[str]) -> List[str]:
    """Make the index contain exactly ``base + selected`` for every file.

    Every file in the plan is written, not only the ones contributing hunks. A
    file whose hunks all belong to a later commit must go back to its base
    content in the index, otherwise its full staged change would ride along in
    this commit.
    """
    touched: List[str] = []
    for change in files:
        chosen = change.hunk_ids() & selected
        text = reconstruct(change, chosen)
        if text == "" and change.status in {"added", "deleted"}:
            # Nothing of an added file is being committed, or a deletion is fully
            # selected: either way the index entry must disappear.
            run_git("update-index", "--force-remove", change.path)
        else:
            set_index_blob(change.path, hash_blob(text), change.mode)
        touched.append(change.path)
    return touched


def summarise(files: Sequence[FileChange]) -> List[Dict[str, object]]:
    """A compact view for prompts and tables."""
    rows: List[Dict[str, object]] = []
    for change in files:
        for hunk in change.hunks:
            rows.append({
                "id": hunk.id,
                "path": hunk.path,
                "section": hunk.section,
                "added": hunk.added_lines,
                "removed": hunk.removed_lines,
                "preview": hunk.body[:6],
            })
    return rows


def render_for_prompt(files: Sequence[FileChange], max_lines_per_hunk: int = 40) -> str:
    """Hunk-by-hunk text for the grouping prompt, with stable ids."""
    chunks: List[str] = []
    for change in files:
        for hunk in change.hunks:
            body = list(hunk.body)
            shown = body[:max_lines_per_hunk]
            more = len(body) - len(shown)
            label = "hunk {}".format(hunk.id)
            where = hunk.section.strip() or "(no section)"
            chunks.append("\n".join(
                ["=== {} in {} — {}".format(label, hunk.path, where)] + shown
                + (["... {} more lines".format(more)] if more > 0 else [])
            ))
    return "\n\n".join(chunks)