# Example: refactor

A behaviour-preserving change. The risk with refactors is a message that claims
new behaviour, which then misleads anyone reading `git log` during an incident.

## What was staged

```diff
diff --git a/src/app/report.py b/src/app/report.py
@@
-def build_report(rows, include_totals, sort_by, descending, currency):
-    if include_totals:
-        total = 0
-        for row in rows:
-            total += row[currency]
-        rows = rows + [{"total": total}]
-    if sort_by:
-        rows = sorted(rows, key=lambda r: r[sort_by], reverse=descending)
-    return rows
+@dataclass(frozen=True)
+class ReportOptions:
+    include_totals: bool = False
+    sort_by: str | None = None
+    descending: bool = False
+    currency: str = "USD"
+
+
+def build_report(rows, options: ReportOptions = ReportOptions()):
+    result = list(rows)
+    if options.include_totals:
+        result.append({"total": sum(row[options.currency] for row in result)})
+    if options.sort_by:
+        result.sort(key=lambda r: r[options.sort_by], reverse=options.descending)
+    return result
```

Four positional booleans became one options object. Behaviour is identical.

## Command

```bash
git add src/app/report.py
commitron commit --style conventional --count 3
```

## Output

```
╭─ Suggested commit messages ──────────────────────────────────────────────╮
│ 1. refactor(report): replace positional flags with a ReportOptions object│
│ 2. refactor(report): group report parameters into a frozen dataclass     │
│ 3. refactor(report): make build_report take an options dataclass         │
╰──────────────────────────────────────────────────────────────────────────╯
Choose a number, e to edit, or c to cancel (1):
```

Option 1 chosen — it names the actual smell being removed.

```
[main c19d3aa] refactor(report): replace positional flags with a ReportOptions object
 1 file changed, 18 insertions(+), 11 deletions(-)
```

## What to watch for

Note that none of the three candidates claim new behaviour. That is not luck: the
model is instructed to describe the staged change only, and the `refactor` type
carries the promise that behaviour is unchanged.

If a candidate does read as a feature ("add totals to reports"), that is your
signal that the diff genuinely changes behaviour and the `refactor` label is
wrong. Fix the commit, not the message.

## gitmoji and plain variants

```bash
commitron commit --style gitmoji
# ♻️ replace positional flags with a ReportOptions object

commitron commit --style plain
# replace positional flags with a ReportOptions object
```

## Refactors that span many files

A rename that touches thirty files produces a large diff. Commitron summarises in
chunks and combines, so the message stays coherent:

```bash
commitron commit --count 3
# refactor: rename ReportRow to ReportEntry across the report package
```

Expect a confirmation prompt for a large diff, and note that multi-chunk analysis
costs more provider quota.
