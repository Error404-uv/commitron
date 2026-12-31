# Providers

Commitron speaks to seven providers. All are configured the same way, so
switching is one command.

```bash
commitron config set provider <name>
commitron config show
commitron doctor        # verifies the key and endpoint for the active provider
```

## Any model you want

The defaults below are starting points, not limits. Commitron sends whatever model
ID you configure, so anything the provider publishes works:

```bash
commitron config set model claude-sonnet-5-6        # Anthropic
commitron config set model gpt-4.1                 # OpenAI
commitron config set model openai/gpt-4o           # OpenRouter slug
commitron config set model qwen2.5-coder:14b       # Ollama tag
commitron config set model ""                      # back to the provider default
```

There is no allow-list and no validation against a hardcoded catalogue: a model
that exists at the provider is a model you can use. `commitron doctor` confirms
the endpoint answers, and `--verbose` prints the model actually sent.

To see exactly what your key unlocks, ask the provider:

```console
$ commitron models                       # active provider
$ commitron models --provider anthropic  # any other provider
$ commitron models --filter coder        # narrow a long list
$ commitron models --set                 # pick and save in one step
```

That list is live — whatever the provider returns for your credential, including
beta and subscription-only models. See the [CLI reference](cli-reference.md#models).

Model IDs do get retired. A retired ID fails with HTTP 404 rather than falling
back, so if a request suddenly stops working, check the provider's model list and
set a current one. See [Model IDs go stale](#model-ids-go-stale).

## At a glance

| Provider | `provider` | Key environment variable | Default model | Free tier |
| --- | --- | --- | --- | --- |
| Google Gemini | `gemini` | `GEMINI_API_KEY` | `gemini-2.5-flash` | Yes |
| OpenAI | `openai` | `OPENAI_API_KEY` | `gpt-4.1-mini` | Paid |
| Anthropic | `anthropic` | `ANTHROPIC_API_KEY` | `claude-haiku-5-5` | Limited |
| Groq | `groq` | `GROQ_API_KEY` | `llama-3.3-70b-versatile` | Yes |
| DeepSeek | `deepseek` | `DEEPSEEK_API_KEY` | `deepseek-chat` | Yes |
| OpenRouter | `openrouter` | `OPENROUTER_API_KEY` | `openai/gpt-4o-mini` | Yes (credit) |
| Ollama | `ollama` | *none* | `qwen2.5-coder:7b` | Local, free |

Only Gemini, OpenAI, Anthropic, Groq, DeepSeek, and OpenRouter need an API key.
`commitron auth set` accepts exactly those six; Ollama has nothing to store.

## Gemini

```bash
export GEMINI_API_KEY="..."        # https://aistudio.google.com/app/apikey
commitron config set provider gemini
```

Free tier with a daily quota. Good default: fast, cheap, competent at commit
messages.

## OpenAI

```bash
export OPENAI_API_KEY="..."
commitron config set provider openai
commitron config set model gpt-4.1-mini
```

Anything available to your account works as a model name.

## Anthropic

```bash
export ANTHROPIC_API_KEY="..."
commitron config set provider anthropic
commitron config set model claude-haiku-5-5
```

Uses the Messages API with the required `anthropic-version` header.

## Groq

```bash
export GROQ_API_KEY="..."          # https://console.groq.com
commitron config set provider groq
```

Very fast inference on open-weight models. If you want a free, snappy setup,
start here.

## DeepSeek

```bash
export DEEPSEEK_API_KEY="..."
commitron config set provider deepseek
```

Useful for code-adjacent work; `deepseek-chat` is the default.

## OpenRouter

```bash
export OPENROUTER_API_KEY="..."    # https://openrouter.ai/keys
commitron config set provider openrouter
commitron config set model anthropic/claude-3.5-sonnet
```

One key, many models. Any model slug OpenRouter publishes can be set with
`config set model`. Commitron sends `HTTP-Referer` and `X-Title` for
attribution.

## Ollama (local)

```bash
ollama pull qwen2.5-coder:7b
commitron config set provider ollama
commitron config set model qwen2.5-coder:7b
```

Nothing leaves your machine. A coding model gives the best commit messages.
Local endpoints default to a single retry attempt instead of three, since a
connection failure to a local daemon is rarely transient.

## Credential precedence

For each request Commitron resolves the key in this order:

1. The provider's environment variable
2. The value saved in the OS keychain (`commitron auth set <provider>`)
3. Fail with a message naming both options

Keys are never written to Commitron's JSON config or profile files. Inspect what
is configured, without revealing secrets:

```bash
commitron auth status
```

## Custom endpoints

Any provider's base URL can be overridden, for a proxy, a gateway, or a
self-hosted model:

```bash
commitron config set base_url https://my-gateway.internal/v1
```

Rules:

- `https://` is required for anything other than `localhost`/`127.0.0.1`
- Query strings and fragments are rejected
- HTTP redirects are never followed, so credentials cannot be forwarded

Reset with `commitron config set base_url ""`.

## Profiles

Keep several setups side by side and switch instantly:

```bash
commitron config profile save work
commitron config profile save local-ollama
commitron config profile list
commitron config profile use local-ollama
```

Profiles store provider, model, and base URL only — never keys.

## Retries and timeouts

Transient failures (HTTP 429, 5xx, timeouts, malformed responses) are retried
with exponential backoff.

| Variable | Default | Meaning |
| --- | --- | --- |
| `COMMITRON_RETRY_COUNT` | 3 (1 for localhost) | Attempts per request |
| `COMMITRON_RETRY_DELAY` | `1.0` | Base delay in seconds, doubled per attempt |

Client errors other than 429 (bad key, unknown model) fail immediately — retrying
them cannot help. Use `--verbose` to see each attempt.

Requests time out after 90 seconds and responses are capped at 2 MB.

## What a request costs

`--verbose` prints the provider, the model, an estimated input token count (characters ÷ 4), the response budget, and whether retries happened.

```console
$ commitron commit --verbose
[debug] provider=groq, model=llama-3.3-70b-versatile
[debug] request tokens ~1180 (4723 characters), response budget 700 tokens
[debug] estimated cost ~$0.002480 at $2.00/M input, $0.50/M output
```

That cost line appears only when you supply prices, because Commitron ships no price table:

```bash
export COMMITRON_PRICE_INPUT_PER_M=2.00    # US dollars per million tokens
export COMMITRON_PRICE_OUTPUT_PER_M=0.50
```

A baked-in table would be wrong more often than right — list prices change, differ per plan, and are discounted for cached input — so the arithmetic is done with your numbers instead. Token counts are always estimates: roughly four characters per token, which is close for code and English prose, less so for other scripts.

Large diffs cost more than the estimate suggests: each chunk is a separate request, then a final request combines the summaries.

## Model IDs go stale

Provider model IDs get retired, and a retired ID returns a hard 404 rather than
silently falling back. Treat every default above as a starting point:

```bash
commitron config set model <current-id>
commitron doctor            # confirms the endpoint answers
```

Anthropic retired `claude-3-haiku-20240307` on 2026-04-20; this document and the
Anthropic adapter default now name `claude-haiku-5-5`. If a request fails with
HTTP 404 or "model not found", check the provider's model list, set the current
ID, and re-run `commitron doctor`.