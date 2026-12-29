# Examples

Real diffs with the messages Commitron produced. Each page shows what was
staged, the command that was run, and the output.

| Example | Style | What it demonstrates |
| --- | --- | --- |
| [Bug fix](bugfix.md) | conventional | A small defensive fix, and why the message names the cause |
| [Feature](feature.md) | conventional | A multi-file feature with tests |
| [Refactor](refactor.md) | plain / gitmoji | Behaviour-preserving change, no functional claim |
| [Splitting commits](split-commits.md) | — | `commitron split` grouping a mixed change into logical commits |

## Reproducing these

Each example is self-contained. In a scratch repository:

```bash
mkdir example && cd example && git init
# create the files shown, then:
git add <paths>
commitron commit --dry-run --style conventional --count 3
```

`--dry-run` prints the chosen message without creating a commit, so you can
compare wording safely.

## A note on variation

A language model does not return identical text twice. The messages below are
representative of a real session, not a golden fixture. What repeats reliably is
the *shape*: a type, an optional scope, an imperative summary, and a body that
names the observable change.

If a result misses, `--count 5` widens the field, `e` at the prompt lets you edit,
and a repository convention (`commitron convention set`) pins the house style.
