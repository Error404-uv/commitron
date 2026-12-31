# Commitron documentation

Start here, then jump to the page you need.

| Page | What it covers |
| --- | --- |
| [Getting started](getting-started.md) | Install, pick a provider, make your first AI commit |
| [Providers](providers.md) | All seven providers, models, keys, and costs |
| [CLI reference](cli-reference.md) | Every command and flag, with examples |
| [Safety model](safety.md) | What Commitron will and will not do to your repository |
| [Troubleshooting](troubleshooting.md) | Common errors and how to fix them |
| [Examples](../examples/) | Real diffs and the messages Commitron produced |

## In one minute

```bash
pip install commitron          # Python 3.11+ and Git required
export GEMINI_API_KEY="..."    # or openai, anthropic, groq, deepseek, openrouter
commitron doctor               # confirm Git, config, credentials, network

git add src/auth.py            # stage only what you want
commitron commit               # get three messages, pick one

commitron models               # what your key unlocks
commitron hook install         # optional: plain `git commit` fills the message
```

## Design in one paragraph

Commitron reads the diff you staged and asks a provider you chose for commit
messages or an explanation. It never stages files for you, never pushes, and
never rewrites history. Every Git call uses an argument array rather than a
shell, provider credentials are never written to disk, and diff content is
delimited in prompts so instructions inside a file cannot redirect the model.

## Getting help

```bash
commitron --help
commitron <command> --help
commitron doctor          # environment health check
commitron git-help --error "fatal: ..."   # explain a Git error
```