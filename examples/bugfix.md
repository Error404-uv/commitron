# Example: bug fix

A defensive fix in a token refresh path. This is the most common case: one file,
a small change, and a message that should explain *why* rather than restate the
diff.

## What was staged

```diff
diff --git a/src/auth/tokens.py b/src/auth/tokens.py
--- a/src/auth/tokens.py
+++ b/src/auth/tokens.py
@@ -18,9 +18,14 @@ def refresh(token: str) -> Token:
     payload = decode(token)
-    if payload["expires_at"] < time.time():
-        raise TokenExpired("refresh token expired")
+    expires_at = payload.get("expires_at")
+    if expires_at is None:
+        raise MalformedToken("refresh token is missing an expiry claim")
+    if expires_at < time.time():
+        raise TokenExpired("refresh token expired")
     return request_new_token(token)
```

## Command

```bash
git add src/auth/tokens.py
commitron commit --style conventional --count 3
```

## Output

```
╭─ Suggested commit messages ──────────────────────────────────────────────╮
│ 1. fix(auth): reject refresh tokens with a missing expiry claim          │
│ 2. fix(auth): handle malformed refresh token payloads without a KeyError │
│ 3. fix(auth): validate the expiry claim before comparing timestamps      │
╰──────────────────────────────────────────────────────────────────────────╯
Choose a number, e to edit, or c to cancel (1):
```

Option 1 was chosen. The resulting commit:

```
[main 8c41f0e] fix(auth): reject refresh tokens with a missing expiry claim
 1 file changed, 7 insertions(+), 2 deletions(-)
```

## Why this is better than the diff

The diff shows a key lookup that became a `.get()` plus a `None` check. On its
own that reads as noise. The message names the actual defect: a token without an
`expires_at` claim used to blow up with a `KeyError`, and now raises a domain
error. A reviewer scanning `git log` learns the failure mode, not the syntax.

Note that all three options are valid `conventional` messages under 72
characters. Option 2 mentions `KeyError`, which is true but leaks an
implementation detail; option 3 describes the mechanism instead of the outcome.
Picking between them is a judgement call, which is why Commitron offers a choice.

## Variants

```bash
commitron commit --style gitmoji
# 🐛 reject refresh tokens without an expiry claim

commitron commit --style plain
# reject refresh tokens that have no expiry claim
```
