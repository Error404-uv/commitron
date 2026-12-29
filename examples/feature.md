# Example: feature

A multi-file feature: a new CLI flag, its wiring, and a test. This is where a
diff-only reading tends to produce messages that describe individual files
instead of the change.

## What was staged

```diff
diff --git a/src/app/cli.py b/src/app/cli.py
@@
     parser.add_argument("--output", default="-")
+    parser.add_argument(
+        "--format",
+        choices=["json", "text", "csv"],
+        default="text",
+        help="Output serialisation format",
+    )
@@
-    render(result, args.output)
+    render(result, args.output, args.format)
```

```diff
diff --git a/src/app/render.py b/src/app/render.py
@@
-def render(data, destination):
-    text = _as_text(data)
+def render(data, destination, fmt="text"):
+    serialise = {"json": _as_json, "text": _as_text, "csv": _as_csv}[fmt]
+    text = serialise(data)
     _write(destination, text)
```

```diff
diff --git a/tests/test_render.py b/tests/test_render.py
@@
+@pytest.mark.parametrize("fmt", ["json", "text", "csv"])
+def test_render_supports_each_format(fmt, tmp_path):
+    out = tmp_path / "out"
+    render({"a": 1}, out, fmt)
+    assert out.read_text().strip()
```

## Command

```bash
git add src/app/cli.py src/app/render.py tests/test_render.py
commitron commit --count 3
```

## Output

```
╭─ Suggested commit messages ──────────────────────────────────────────────╮
│ 1. feat(cli): add --format flag with json, text, and csv output          │
│ 2. feat(render): support json and csv serialisation alongside text       │
│ 3. feat: let --output serialise as json, text, or csv                    │
╰──────────────────────────────────────────────────────────────────────────╯
Choose a number, e to edit, or c to cancel (1):
```

Chosen: option 1, scoped to `cli`, because the user-facing surface is the flag.
Option 2 is defensible if you think of the change as living in `render`.

```
[main 2f77b91] feat(cli): add --format flag with json, text, and csv output
 3 files changed, 34 insertions(+), 3 deletions(-)
```

## Why the body matters here

One line is enough for this size. For a feature that needs rationale — a
migration, a schema change, a behaviour switch — write the body yourself with
`e` at the prompt:

```
feat(cli): add --format flag with json, text, and csv output

Consumers piping --output were parsing a human-oriented text format.
JSON and CSV are now first-class so scripts do not need to scrape text.

The default is unchanged, so existing output is unaffected.
```

Commitron gives you the subject; the reasoning is yours. That division is the
point — a model can see the diff, not your intent.

## When the diff spans unrelated work

If a feature commit also fixes an unrelated bug, the message will be vague
because the change is. Use `commitron split` first:

```bash
commitron split
```

See [splitting commits](split-commits.md).
