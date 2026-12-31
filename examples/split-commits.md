# Example: splitting a mixed change

The diff you have staged is often two changes wearing one coat. `commitron split`
reads the staged files and proposes logical groups — it does not stage, unstage,
or commit anything.

## What was staged

Five files, two unrelated intentions: a feature and a CI fix.

```
$ commitron files
src/api/handlers.py
src/api/schemas.py
tests/test_handlers.py
.github/workflows/ci.yml
docs/contributing.md
```

## Command

```bash
commitron split
```

## Output

```
╭─ Suggested commit groups ─────────────────────────────────────────────────╮
│ 1. feat(api): add pagination to the list handlers                          │
│    Adds cursor parsing, response schema, and handler tests.                │
│    Files: src/api/handlers.py, src/api/schemas.py, tests/test_handlers.py  │
│                                                                            │
│ 2. ci: cache pip downloads and fail on missing artifacts                   │
│    Tightens the workflow and documents the release steps.                  │
│    Files: .github/workflows/ci.yml, docs/contributing.md                   │
╰────────────────────────────────────────────────────────────────────────────╯
```

Suggestions only. Your index is untouched.

## Applying the split

`split` never mutates the index, so you group the commits yourself:

```bash
# First commit: the feature
git reset                                  # unstage everything, keep the work
git add src/api/handlers.py src/api/schemas.py tests/test_handlers.py
commitron commit                           # feat(api): add pagination ...

# Second commit: the CI fix
git add .github/workflows/ci.yml docs/contributing.md
commitron commit                           # ci: cache pip downloads ...
```

Using `git reset` (mixed) is safe: it clears the index and leaves your working
tree untouched. `commitron stage` is the same idea with a menu instead of paths.

## Why the split is worth the effort

One commit per intention means:

- `git revert` undoes exactly one thing
- `git log --oneline` reads as a history, not a diary
- a bisect lands on the change that caused a regression, not its neighbour

## Validation the tool performs

Every staged path must appear in exactly one group. A response that omits a file,
duplicates one, or invents a path that was never staged is rejected outright:

```
AI error: The AI grouping did not account for every staged file exactly once
(omitted files: docs/contributing.md).
```

Retry, or group the files yourself. Silently dropping a file from the plan is the
failure mode worth rejecting.

## When it declines

```bash
commitron split
# AI error: Logical commit suggestions need at least two staged files.
```

With one file there is nothing to group. Use plain `commit`.

## When the two changes are in the same file

File-level grouping cannot help here, so reach for hunks. One file, two
intentions: a bug fix near the top and an unrelated rename near the bottom.

```bash
commitron split --hunks
```

```
┌─────────────────────────────── Commit 1 of 2 ───────────────────────────────┐
│ Message: fix(auth): reject refresh tokens with no expiry claim              │
│ Reason: the decoder now guards a missing claim instead of raising KeyError  │
│ Hunks:                                                                      │
│   - src/auth/tokens.py#1                                                    │
└─────────────────────────────────────────────────────────────────────────────┘
┌─────────────────────────────── Commit 2 of 2 ───────────────────────────────┐
│ Message: refactor(auth): rename decode to decode_unverified                 │
│ Reason: the name now matches what the function actually promises            │
│ Hunks:                                                                      │
│   - src/auth/tokens.py#2                                                    │
└─────────────────────────────────────────────────────────────────────────────┘

Plan only: the index was not touched.
```

Hunk ids are `path#n`, numbered from the top of each file. Nothing has moved yet.

### Applying it

```bash
commitron split --hunks --apply
```

```
Create 2 commits from these hunks? Each is staged and committed in order. [y/N]: y
[1/2] fix(auth): reject refresh tokens with no expiry claim
[2/2] refactor(auth): rename decode to decode_unverified
Created 2 commit(s). The index matches the working tree.
```

Each commit contains exactly the lines from its group. `git show HEAD~1` shows
only the fix; `git show HEAD` shows only the rename.

### Why it refuses instead of guessing

Three cases stop it before anything is sent:

- **A path it cannot split safely** — binary content, a rename, a copy, a
  symlink, a submodule, or a file with no trailing newline. Unstage that path and
  run again; the rest can still be split.
- **A plan that does not cover the diff exactly** — an invented hunk id, a
  dropped hunk, a hunk in two groups, or a plan that collapses to one group.
- **A rebuild that does not match the index.** Before staging, every file is
  rebuilt from all its hunks and compared by object id with the blob already
  staged. If they differ, the model of the diff is wrong and the tool says so
  rather than writing a tree that looks right:

```
Refusing to split src/auth/tokens.py: rebuilding it from its hunks did not
reproduce the staged content (63872b3a6b18 != 17f6c35100c0). Nothing was staged.
```

That last check is the one that matters. It also catches an encoding the reader
mangled, which a text comparison would hide.

### When to prefer file-level

If the changes already live in separate files, `commitron split` is simpler: one
group per file, nothing rewritten. Reach for `--hunks` only when a single file
genuinely carries two intentions.
