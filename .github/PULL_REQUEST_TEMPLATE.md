## What does this change?

<!-- One or two sentences. Link the issue this closes, if any: Closes #123 -->

## Why?

<!-- The problem being solved. Skip if the linked issue covers it. -->

## Type of change

- [ ] Bug fix (non-breaking)
- [ ] New feature (non-breaking)
- [ ] Breaking change (existing behaviour or CLI changes)
- [ ] Documentation only
- [ ] Internal refactor or test-only change

## Safety checklist

Commitron's guarantees must not regress. Confirm:

- [ ] No new path runs `git add .` or stages files the user did not select
- [ ] No new path pushes, resets, stashes, or rewrites history
- [ ] Provider URLs still validate (HTTPS required for remote hosts, redirects refused)
- [ ] API keys are still never written to JSON config or profiles
- [ ] Untrusted content (diffs, commit messages, pasted errors) is still delimited in prompts
- [ ] No secret value is printed to the terminal or added to logs

## Verification

- [ ] `ruff check src tests` passes
- [ ] `pytest` passes locally
- [ ] `coverage report --fail-under=80` passes
- [ ] `python -m build` and `twine check --strict dist/*` pass
- [ ] Tested on: <!-- e.g. Windows 11 / Python 3.12, Ubuntu 24.04 / Python 3.11 -->
- [ ] New or changed behaviour is covered by tests
- [ ] README / CHANGELOG updated if user-facing

## Notes for reviewers

<!-- Anything non-obvious: trade-offs, follow-ups, parts you are unsure about. -->
