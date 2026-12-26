# Security Policy

## Supported versions

| Version | Supported |
| ------- | --------- |
| 1.0.x (rc and stable) | :white_check_mark: |
| < 1.0 | :x: |

Security fixes are released on the latest `1.0.x` line.

## Reporting a vulnerability

**Please do not open a public issue for security problems.**

Report privately through GitHub's [private vulnerability reporting](https://github.com/Error404-uv/commitron/security/advisories/new).

Include, where possible:

- A description of the issue and its impact
- Steps to reproduce (a minimal repository or command sequence helps)
- The Commitron version (`commitron --version`), OS, and Python version
- Any relevant logs (redact API keys and repository contents first)

### What to expect

- Acknowledgement within **72 hours**
- An assessment and remediation plan within **7 days**
- Credit in the release notes once a fix ships, unless you prefer to stay anonymous

## Scope

Commitron is a local CLI. Relevant reports include:

- Credential handling (API keys sent to unexpected endpoints, keychain misuse)
- Command injection or unsafe Git invocation
- Path traversal via repository-supplied files (`.commitron.json`, file names)
- Prompt-injection paths that could cause data exfiltration
- Dependency vulnerabilities with a reachable exploit path

Out of scope:

- Vulnerabilities in the AI provider you configure (report those upstream)
- Denial of service from intentionally oversized local diffs (bounded by design)
- Issues requiring an already-compromised local machine

## Security design notes

- API keys are never written to Commitron's JSON config or profile files. They are read from environment variables or the optional OS keychain.
- Remote provider endpoints must use HTTPS; redirects are not followed, so credentials cannot be forwarded.
- Diffs, commit messages, and pasted errors are treated as untrusted data in prompts.
- Commitron never runs `git add .`, never force-pushes, and never rewrites history.
- A local heuristic scanner warns before content that looks like a secret is sent to a provider. It is best-effort, not a substitute for reviewing what you stage.
