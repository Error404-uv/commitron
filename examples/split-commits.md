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
