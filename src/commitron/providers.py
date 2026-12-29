"""AI provider adapters. Each adapter owns its endpoint and authentication details."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Protocol

from .credentials import get_credential

# ---------------------------------------------------------------------------
# Provider registry (extensible; new providers via register_provider)
# ---------------------------------------------------------------------------

PROVIDERS: Dict[str, Any] = {}
PROVIDER_KEY_VARS: Dict[str, str] = {}
DEFAULT_MODELS: Dict[str, str] = {}
DEFAULT_URLS: Dict[str, str] = {}


def register_provider(
    name: str,
    provider_class: Any,
    key_env: str = "",
    default_model: str = "",
    default_url: str = "",
) -> None:
    """Register a new AI provider adapter.

    - name: lowercase provider name (e.g. "groq", "anthropic")
    - provider_class: class(model, base_url) implementing the same contract
    - key_env: environment variable for the API key ("", if no key required)
    - default_model / default_url: fallbacks when user does not configure them
    """
    PROVIDERS[name.lower()] = provider_class
    if key_env:
        PROVIDER_KEY_VARS[name.lower()] = key_env
    if default_model:
        DEFAULT_MODELS[name.lower()] = default_model
    if default_url:
        DEFAULT_URLS[name.lower()] = default_url


class ProviderError(RuntimeError):
    """Raised when a provider request or response fails."""


class AIProvider(Protocol):
    """Common contract implemented by every provider adapter."""

    def generate(self, prompt: str, max_tokens: int) -> str:
        """Generate plain text from a prompt."""


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Do not forward provider credentials through unexpected redirects."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _request_json(url: str, payload: Dict | None, headers: Dict[str, str], method: str = "POST") -> Dict:
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    request_headers = dict(headers)
    if body is not None:
        request_headers = {"Content-Type": "application/json", **request_headers}
    request = urllib.request.Request(url, data=body, headers=request_headers, method=method)
    opener = urllib.request.build_opener(_NoRedirectHandler())
    default_retries = 1 if "localhost" in url or "127.0.0.1" in url else 3
    max_retries = int(os.environ.get("COMMITRON_RETRY_COUNT", str(default_retries)))
    base_delay = float(os.environ.get("COMMITRON_RETRY_DELAY", "1.0"))
    verbose = os.environ.get("COMMITRON_VERBOSE", "").strip().lower() in {"1", "true", "yes"}
    last_exc: BaseException | None = None
    for attempt in range(1, max_retries + 1):
        try:
            with opener.open(request, timeout=90) as response:
                raw_bytes = response.read(2_000_001)
            if len(raw_bytes) > 2_000_000:
                raise ProviderError("AI provider response exceeded the 2 MB safety limit.")
            raw = raw_bytes.decode("utf-8")
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ProviderError("AI provider returned an unexpected response.")
            if "error" in data:
                error = data["error"]
                detail = error.get("message", str(error)) if isinstance(error, dict) else str(error)
                raise ProviderError(str(detail))
            return data
        except urllib.error.HTTPError as exc:
            # Retry transient errors: rate limits (429), server errors (5xx), timeouts (408/503).
            # Client errors (4xx) other than 429 are not retried; report immediately.
            if 400 <= exc.code < 500 and exc.code != 429:
                detail = exc.read(1000).decode("utf-8", "replace")
                raise ProviderError("AI provider returned HTTP {}: {}".format(exc.code, detail)) from exc
            last_exc = exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_exc = exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            # Malformed response may be transient; retry before failing.
            last_exc = exc
        except Exception as exc:
            last_exc = exc

        if attempt == max_retries:
            raise ProviderError("AI request failed after {} attempts: {}".format(max_retries, str(last_exc))) from last_exc
        delay = base_delay * (2 ** (attempt - 1))
        if verbose:
            print("[debug] AI request attempt {}/{} failed ({}); retrying in {:.1f}s...".format(
                attempt, max_retries, type(last_exc).__name__, delay))
        time.sleep(delay)
    raise ProviderError("AI request failed.")


def _extract_text(data: Dict, provider: str) -> str:
    try:
        if provider == "gemini":
            return "\n".join(
                part["text"] for part in data["candidates"][0]["content"]["parts"]
                if isinstance(part, dict) and isinstance(part.get("text"), str)
            )
        if provider in {"openai", "groq", "deepseek", "openrouter"}:
            content = data["choices"][0]["message"]["content"]
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                text_parts = [
                    item.get("text", "") for item in content
                    if isinstance(item, dict) and isinstance(item.get("text"), str)
                ]
                return "\n".join(text_parts)
        if provider == "ollama":
            return data["message"]["content"]
        if provider == "anthropic":
            return "\n".join(
                part["text"] for part in data.get("content", [])
                if isinstance(part, dict) and isinstance(part.get("text"), str)
            )
    except (KeyError, IndexError, TypeError) as exc:
        raise ProviderError("{}. returned no usable text.".format(provider.title())) from exc
    raise ProviderError("{}. returned no usable text.".format(provider.title()))


class BaseProvider:
    """Common helpers for HTTP-based provider adapters."""

    def __init__(self, model: str, base_url: str):
        self.model = model
        self.base_url = base_url

    def _request(self, endpoint: str, payload: Dict) -> str:
        url = self.base_url.rstrip("/") + "/" + endpoint.lstrip("/")
        data = _request_json(url, payload, self.headers())
        return _extract_text(data, self.PROVIDER_NAME)

    def _get(self, path_or_url: str, query: str = "") -> Dict:
        url = path_or_url if path_or_url.startswith(("http://", "https://")) else (
            self.base_url.rstrip("/") + "/" + path_or_url.lstrip("/")
        )
        if query:
            url = url + ("&" if "?" in url else "?") + query
        return _request_json(url, None, self.headers(), method="GET")

    def headers(self) -> Dict[str, str]:
        return {}

    def list_models(self) -> List[str]:
        """Return the model IDs this provider will accept for the current credential.

        Adapters that expose a listing endpoint override this. Raises
        ProviderError when the provider has no listing endpoint or the credential
        is rejected.
        """
        raise ProviderError("{} does not expose a model listing.".format(self.PROVIDER_NAME.title()))

    def _models_from_openai_shape(self, payload: Dict) -> List[str]:
        entries = payload.get("data")
        if not isinstance(entries, list):
            raise ProviderError("{} returned an unexpected model list.".format(self.PROVIDER_NAME.title()))
        ids = [entry["id"] for entry in entries
               if isinstance(entry, dict) and isinstance(entry.get("id"), str)]
        return sorted(dict.fromkeys(ids), key=str.casefold)

    def _models_from_names(self, payload: Dict, field: str = "models", strip_prefix: str = "") -> List[str]:
        entries = payload.get(field)
        if not isinstance(entries, list):
            raise ProviderError("{} returned an unexpected model list.".format(self.PROVIDER_NAME.title()))
        names = []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            value = entry.get("name") or entry.get("id") or entry.get("model")
            if not isinstance(value, str):
                continue
            names.append(value[len(strip_prefix):] if strip_prefix and value.startswith(strip_prefix) else value)
        return sorted(dict.fromkeys(names), key=str.casefold)


class GeminiProvider(BaseProvider):
    PROVIDER_NAME = "gemini"

    def generate(self, prompt: str, max_tokens: int) -> str:
        api_key = get_credential(self.PROVIDER_NAME)
        if not api_key:
            raise ProviderError("No Gemini API key found. Set GEMINI_API_KEY or save one with 'commitron auth set gemini'.")
        endpoint = urllib.parse.quote(self.model, safe="") + ":generateContent"
        payload = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.35, "maxOutputTokens": max_tokens},
        }
        return self._request(endpoint, payload)

    def headers(self) -> Dict[str, str]:
        return {"x-goog-api-key": get_credential(self.PROVIDER_NAME)}

    def list_models(self) -> List[str]:
        data = self._get(self.base_url, "pageSize=1000")
        return self._models_from_names(data, "models", strip_prefix="models/")


class OpenAIProvider(BaseProvider):
    PROVIDER_NAME = "openai"

    def generate(self, prompt: str, max_tokens: int) -> str:
        api_key = get_credential(self.PROVIDER_NAME)
        if not api_key:
            raise ProviderError("No OpenAI API key found. Set OPENAI_API_KEY or save one with 'commitron auth set openai'.")
        endpoint = "chat/completions"
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.35,
            "max_completion_tokens": max_tokens,
        }
        return self._request(endpoint, payload)

    def headers(self) -> Dict[str, str]:
        return {"Authorization": "Bearer " + get_credential(self.PROVIDER_NAME)}

    def list_models(self) -> List[str]:
        return self._models_from_openai_shape(self._get("models"))


class OllamaProvider(BaseProvider):
    PROVIDER_NAME = "ollama"

    def list_models(self) -> List[str]:
        return self._models_from_names(self._get("api/tags"), "models")

    def generate(self, prompt: str, max_tokens: int) -> str:
        endpoint = "api/chat"
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "options": {"temperature": 0.35, "num_predict": max_tokens},
        }
        return self._request(endpoint, payload)


class AnthropicProvider(BaseProvider):
    PROVIDER_NAME = "anthropic"

    def generate(self, prompt: str, max_tokens: int) -> str:
        api_key = get_credential(self.PROVIDER_NAME)
        if not api_key:
            raise ProviderError(
                "No Anthropic API key found. Set ANTHROPIC_API_KEY or save one with 'commitron auth set anthropic'."
            )
        endpoint = "messages"
        # Deliberately no temperature/top_p/top_k. Anthropic removed sampling
        # parameters for current models: on API version 2026-10-21 they are gone,
        # and earlier versions return 400 when a non-default value is sent to
        # Claude 4.7 and later. Anthropic's own defaults suit commit messages.
        payload = {
            "model": self.model or "claude-haiku-5-5",
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
        }
        return self._request(endpoint, payload)

    def headers(self) -> Dict[str, str]:
        return {
            "x-api-key": get_credential(self.PROVIDER_NAME),
            "anthropic-version": "2023-06-01",
        }

    def list_models(self) -> List[str]:
        return self._models_from_openai_shape(self._get("models", "limit=1000"))


class GroqProvider(BaseProvider):
    PROVIDER_NAME = "groq"

    def generate(self, prompt: str, max_tokens: int) -> str:
        api_key = get_credential(self.PROVIDER_NAME)
        if not api_key:
            raise ProviderError(
                "No Groq API key found. Set GROQ_API_KEY or save one with 'commitron auth set groq'."
            )
        endpoint = "chat/completions"
        payload = {
            "model": self.model or "llama-3.3-70b-versatile",
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": 0.35,
        }
        return self._request(endpoint, payload)

    def headers(self) -> Dict[str, str]:
        return {"Authorization": "Bearer " + get_credential(self.PROVIDER_NAME)}

    def list_models(self) -> List[str]:
        return self._models_from_openai_shape(self._get("models"))


class DeepSeekProvider(BaseProvider):
    PROVIDER_NAME = "deepseek"

    def generate(self, prompt: str, max_tokens: int) -> str:
        api_key = get_credential(self.PROVIDER_NAME)
        if not api_key:
            raise ProviderError(
                "No DeepSeek API key found. Set DEEPSEEK_API_KEY or save one with 'commitron auth set deepseek'."
            )
        endpoint = "chat/completions"
        payload = {
            "model": self.model or "deepseek-chat",
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": 0.35,
        }
        return self._request(endpoint, payload)

    def headers(self) -> Dict[str, str]:
        return {"Authorization": "Bearer " + get_credential(self.PROVIDER_NAME)}

    def list_models(self) -> List[str]:
        return self._models_from_openai_shape(self._get("models"))


class OpenRouterProvider(BaseProvider):
    PROVIDER_NAME = "openrouter"

    def generate(self, prompt: str, max_tokens: int) -> str:
        api_key = get_credential(self.PROVIDER_NAME)
        if not api_key:
            raise ProviderError(
                "No OpenRouter API key found. Set OPENROUTER_API_KEY or save one with 'commitron auth set openrouter'."
            )
        endpoint = "chat/completions"
        payload = {
            "model": self.model or "openai/gpt-4o-mini",
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": 0.35,
        }
        return self._request(endpoint, payload)

    def headers(self) -> Dict[str, str]:
        return {
            "Authorization": "Bearer " + get_credential(self.PROVIDER_NAME),
            "HTTP-Referer": "https://github.com/Error404-uv/commitron",
            "X-Title": "commitron",
        }

    def list_models(self) -> List[str]:
        return self._models_from_openai_shape(self._get("models"))


def create_provider(name: str, model: str = "", base_url: str = "") -> AIProvider:
    """Create the configured provider adapter without making a network request."""
    provider_name = name.lower()
    if provider_name not in PROVIDERS:
        raise ProviderError(
            "Unsupported AI provider: {}. Supported providers: {}."
            .format(provider_name, ", ".join(sorted(PROVIDERS)))
        )
    resolved_model = model.strip() or DEFAULT_MODELS.get(provider_name, "")
    resolved_url = base_url.strip() or DEFAULT_URLS.get(provider_name, "")
    return PROVIDERS[provider_name](resolved_model, resolved_url)


# ---------------------------------------------------------------------------
# Bootstrap: register built-in providers (all have free tiers or no-key)
# ---------------------------------------------------------------------------

register_provider("gemini", GeminiProvider, "GEMINI_API_KEY", "gemini-2.5-flash",
                  "https://generativelanguage.googleapis.com/v1beta/models")
register_provider("openai", OpenAIProvider, "OPENAI_API_KEY", "gpt-4.1-mini",
                  "https://api.openai.com/v1")
register_provider("ollama", OllamaProvider, "", "qwen2.5-coder:7b", "http://localhost:11434")
register_provider("anthropic", AnthropicProvider, "ANTHROPIC_API_KEY", "claude-haiku-5-5",
                  "https://api.anthropic.com/v1")
register_provider("groq", GroqProvider, "GROQ_API_KEY", "llama-3.3-70b-versatile",
                  "https://api.groq.com/openai/v1")
register_provider("deepseek", DeepSeekProvider, "DEEPSEEK_API_KEY", "deepseek-chat",
                  "https://api.deepseek.com/v1")
register_provider("openrouter", OpenRouterProvider, "OPENROUTER_API_KEY", "openai/gpt-4o-mini",
                  "https://openrouter.ai/api/v1")