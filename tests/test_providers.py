"""Tests for the extended multi-provider system (Anthropic, Groq, DeepSeek, OpenRouter)."""
import pytest


def _configure(monkeypatch, provider, model="", base_url=""):
    """Point ai.load_config at a provider without touching disk."""
    from commitron import ai

    monkeypatch.setattr(ai, "load_config", lambda: {
        "provider": provider, "model": model, "base_url": base_url,
    })


# ---------------------------------------------------------------------------
# Anthropic
# ---------------------------------------------------------------------------
def test_anthropic_request_uses_messages_endpoint(monkeypatch):
    from commitron import ai

    _configure(monkeypatch, "anthropic", "claude-haiku-5-5")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")

    captured = {}

    def fake_request(url, payload, headers):
        captured["url"] = url
        captured["payload"] = payload
        captured["headers"] = headers
        return {"content": [{"type": "text", "text": "fix: anthropic response"}]}

    monkeypatch.setattr("commitron.providers._request_json", fake_request)
    result = ai.generate_messages("diff", 1)
    assert result == ["fix: anthropic response"]
    assert captured["url"] == "https://api.anthropic.com/v1/messages"
    assert captured["headers"]["x-api-key"] == "sk-ant-test"
    assert captured["headers"]["anthropic-version"] == "2023-06-01"
    assert captured["payload"]["model"] == "claude-haiku-5-5"
    # Anthropic rejects non-default sampling parameters on Claude 4.7+, so the
    # request must not carry any of them.
    for param in ("temperature", "top_p", "top_k"):
        assert param not in captured["payload"], param
    assert captured["payload"]["max_tokens"] > 0


def test_anthropic_missing_key_raises_provider_error(monkeypatch):
    from commitron import ai
    from commitron.ai import AIError

    _configure(monkeypatch, "anthropic")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    with pytest.raises(AIError, match="No Anthropic API key found"):
        ai.generate_messages("diff", 1)


# ---------------------------------------------------------------------------
# Groq
# ---------------------------------------------------------------------------
def test_groq_request_uses_chat_completions(monkeypatch):
    from commitron import ai

    _configure(monkeypatch, "groq", "llama-3.3-70b-versatile")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")

    captured = {}

    def fake_request(url, payload, headers):
        captured["url"] = url
        captured["headers"] = headers
        return {"choices": [{"message": {"content": "fix: groq response"}}]}

    monkeypatch.setattr("commitron.providers._request_json", fake_request)
    result = ai.generate_messages("diff", 1)
    assert result == ["fix: groq response"]
    assert captured["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer gsk_test"


def test_groq_custom_base_url_is_used(monkeypatch):
    from commitron import ai

    _configure(monkeypatch, "groq", "llama-3.3-70b-versatile",
               base_url="https://my.groq.fork.test/v1")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")

    captured = {}

    def fake_request(url, payload, headers):
        captured["url"] = url
        return {"choices": [{"message": {"content": "fix: custom endpoint"}}]}

    monkeypatch.setattr("commitron.providers._request_json", fake_request)
    result = ai.generate_messages("diff", 1)
    assert result == ["fix: custom endpoint"]
    assert captured["url"] == "https://my.groq.fork.test/v1/chat/completions"


def test_groq_missing_key_raises_provider_error(monkeypatch):
    from commitron import ai
    from commitron.ai import AIError

    _configure(monkeypatch, "groq")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    with pytest.raises(AIError, match="No Groq API key found"):
        ai.generate_messages("diff", 1)


# ---------------------------------------------------------------------------
# DeepSeek
# ---------------------------------------------------------------------------
def test_deepseek_request_uses_chat_completions(monkeypatch):
    from commitron import ai

    _configure(monkeypatch, "deepseek", "deepseek-chat")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-ds-test")

    captured = {}

    def fake_request(url, payload, headers):
        captured["url"] = url
        captured["headers"] = headers
        captured["payload"] = payload
        return {"choices": [{"message": {"content": "fix: deepseek response"}}]}

    monkeypatch.setattr("commitron.providers._request_json", fake_request)
    result = ai.generate_messages("diff", 1)
    assert result == ["fix: deepseek response"]
    assert captured["url"] == "https://api.deepseek.com/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer sk-ds-test"
    assert captured["payload"]["model"] == "deepseek-chat"
    assert captured["payload"]["max_tokens"] is not None


def test_deepseek_missing_key_raises_provider_error(monkeypatch):
    from commitron import ai
    from commitron.ai import AIError

    _configure(monkeypatch, "deepseek")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)

    with pytest.raises(AIError, match="No DeepSeek API key found"):
        ai.generate_messages("diff", 1)


# ---------------------------------------------------------------------------
# OpenRouter
# ---------------------------------------------------------------------------
def test_openrouter_request_includes_attribution_headers(monkeypatch):
    from commitron import ai

    _configure(monkeypatch, "openrouter", "openai/gpt-4o-mini")
    monkeypatch.setenv("OPENROUTER_API_KEY", "or_test")

    captured = {}

    def fake_request(url, payload, headers):
        captured["url"] = url
        captured["headers"] = headers
        return {"choices": [{"message": {"content": "fix: openrouter response"}}]}

    monkeypatch.setattr("commitron.providers._request_json", fake_request)
    result = ai.generate_messages("diff", 1)
    assert result == ["fix: openrouter response"]
    assert captured["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer or_test"
    assert captured["headers"]["HTTP-Referer"] == "https://github.com/Error404-uv/commitron"
    assert captured["headers"]["X-Title"] == "commitron"


def test_openrouter_missing_key_raises_provider_error(monkeypatch):
    from commitron import ai
    from commitron.ai import AIError

    _configure(monkeypatch, "openrouter")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)

    with pytest.raises(AIError, match="No OpenRouter API key found"):
        ai.generate_messages("diff", 1)


# ---------------------------------------------------------------------------
# Response extraction for the new providers
# ---------------------------------------------------------------------------
def test_extract_text_handles_openai_compatible_providers():
    from commitron.providers import _extract_text

    payload = {"choices": [{"message": {"content": "fix: shared format"}}]}
    for provider in ("openai", "groq", "deepseek", "openrouter"):
        assert _extract_text(payload, provider) == "fix: shared format"


def test_extract_text_handles_anthropic_content_blocks():
    from commitron.providers import _extract_text

    payload = {"content": [
        {"type": "text", "text": "first"},
        {"type": "text", "text": "second"},
        {"type": "tool_use", "id": "ignored"},
    ]}
    assert _extract_text(payload, "anthropic") == "first\nsecond"


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------
def test_register_provider_adds_new_provider():
    from commitron import providers

    class CustomProvider(providers.BaseProvider):
        PROVIDER_NAME = "customprov"

    providers.register_provider(
        "customprov", CustomProvider, "CUSTOM_API_KEY", "custom-model",
        "https://custom.example.test",
    )
    assert providers.PROVIDERS["customprov"] is CustomProvider
    assert providers.PROVIDER_KEY_VARS["customprov"] == "CUSTOM_API_KEY"
    assert providers.DEFAULT_MODELS["customprov"] == "custom-model"
    assert providers.DEFAULT_URLS["customprov"] == "https://custom.example.test"


def test_create_provider_rejects_unknown_provider():
    from commitron import providers
    from commitron.providers import ProviderError

    with pytest.raises(ProviderError, match="Unsupported AI provider"):
        providers.create_provider("not-a-provider")


def test_all_built_in_providers_registered():
    from commitron import providers

    expected = {"gemini", "openai", "ollama", "anthropic", "groq", "deepseek", "openrouter",
                "customprov"}  # customprov registered by an earlier test in this module
    assert expected <= set(providers.PROVIDERS)
    for name in expected - {"customprov"}:
        assert providers.PROVIDERS[name].PROVIDER_NAME == name


def test_default_models_match_registry():
    from commitron.providers import DEFAULT_MODELS

    assert DEFAULT_MODELS["gemini"] == "gemini-2.5-flash"
    assert DEFAULT_MODELS["openai"] == "gpt-4.1-mini"
    assert DEFAULT_MODELS["ollama"] == "qwen2.5-coder:7b"
    assert DEFAULT_MODELS["anthropic"] == "claude-haiku-5-5"
    assert DEFAULT_MODELS["groq"] == "llama-3.3-70b-versatile"
    assert DEFAULT_MODELS["deepseek"] == "deepseek-chat"
    assert DEFAULT_MODELS["openrouter"] == "openai/gpt-4o-mini"


def test_every_provider_has_key_env_or_is_local():
    from commitron import providers

    for name in providers.PROVIDERS:
        if name == "ollama":
            assert not providers.PROVIDER_KEY_VARS.get(name)
        else:
            assert providers.PROVIDER_KEY_VARS.get(name), name


def test_config_accepts_all_registered_providers(monkeypatch, tmp_path):
    from commitron import config

    monkeypatch.setattr(config, "config_path", lambda: tmp_path / "config.json")
    for name in ("gemini", "openai", "ollama", "anthropic", "groq", "deepseek", "openrouter"):
        config.save_config({"provider": name})
        assert config.load_config()["provider"] == name


def test_config_rejects_unknown_provider(monkeypatch, tmp_path):
    from commitron import config

    monkeypatch.setattr(config, "config_path", lambda: tmp_path / "config.json")
    with pytest.raises(ValueError, match="Unsupported provider"):
        config.save_config({"provider": "not-a-provider"})


# ---------------------------------------------------------------------------
# `commitron models` - listing what the configured credential can actually use
# ---------------------------------------------------------------------------
def _models_env(monkeypatch, tmp_path, provider, model=""):
    from commitron import cli

    monkeypatch.setattr(cli, "config_path", lambda: tmp_path / "config.json")
    monkeypatch.setattr(cli, "load_config",
                        lambda: {"provider": provider, "model": model, "base_url": ""})
    return cli


def _fake_listing(monkeypatch, payload, captured=None):
    captured = captured if captured is not None else {}

    def fake(url, body, headers, method="POST"):
        captured["url"] = url
        captured["body"] = body
        captured["method"] = method
        captured["headers"] = headers
        return payload

    monkeypatch.setattr("commitron.providers._request_json", fake)
    return captured


def test_models_lists_openai_models(monkeypatch, capsys, tmp_path):
    cli = _models_env(monkeypatch, tmp_path, "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    captured = _fake_listing(monkeypatch, {"data": [{"id": "gpt-4.1"}, {"id": "gpt-4.1-mini"}]})

    assert cli.main(["models"]) == 0
    out = capsys.readouterr().out
    assert "gpt-4.1-mini" in out and "gpt-4.1" in out
    assert captured["url"] == "https://api.openai.com/v1/models"
    assert captured["method"] == "GET"
    assert captured["body"] is None                      # a listing must not send a body
    assert captured["headers"]["Authorization"] == "Bearer sk-test"


def test_models_gemini_strips_the_models_prefix(monkeypatch, capsys, tmp_path):
    cli = _models_env(monkeypatch, tmp_path, "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "gm-test")
    captured = _fake_listing(monkeypatch, {"models": [
        {"name": "models/gemini-2.5-flash"}, {"name": "models/gemini-2.5-pro"}]})

    assert cli.main(["models"]) == 0
    out = capsys.readouterr().out
    assert "gemini-2.5-flash" in out
    assert "models/models/" not in out                   # prefix stripped for usability
    assert "pageSize=1000" in captured["url"]
    assert captured["headers"]["x-goog-api-key"] == "gm-test"


def test_models_anthropic_requests_a_large_page(monkeypatch, capsys, tmp_path):
    cli = _models_env(monkeypatch, tmp_path, "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant")
    captured = _fake_listing(monkeypatch, {"data": [{"id": "claude-haiku-5-5"}]})

    assert cli.main(["models"]) == 0
    out = capsys.readouterr().out
    assert "claude-haiku-5-5" in out
    assert captured["url"] == "https://api.anthropic.com/v1/models?limit=1000"
    assert captured["headers"]["anthropic-version"]


def test_models_ollama_reads_local_tags(monkeypatch, capsys, tmp_path):
    cli = _models_env(monkeypatch, tmp_path, "ollama")
    captured = _fake_listing(monkeypatch, {"models": [{"name": "qwen2.5-coder:7b"}]})

    assert cli.main(["models"]) == 0
    out = capsys.readouterr().out
    assert "qwen2.5-coder:7b" in out
    assert captured["url"] == "http://localhost:11434/api/tags"


def test_models_filter_narrows_the_list(monkeypatch, capsys, tmp_path):
    cli = _models_env(monkeypatch, tmp_path, "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk")
    _fake_listing(monkeypatch, {"data": [{"id": "llama-3.3-70b-versatile"},
                                         {"id": "whisper-large-v3"}]})

    assert cli.main(["models", "--filter", "llama"]) == 0
    out = capsys.readouterr().out
    assert "llama-3.3-70b-versatile" in out
    assert "whisper-large-v3" not in out


def test_models_reports_a_missing_key(monkeypatch, capsys, tmp_path):
    cli = _models_env(monkeypatch, tmp_path, "groq")
    monkeypatch.setattr(cli, "get_credential", lambda provider: "")

    assert cli.main(["models"]) == 1
    out = capsys.readouterr().out
    # Output is wrapped by the console, so assert on tokens not on a phrase.
    assert "GROQ_API_KEY" in out
    assert "auth set" in out


def test_models_surfaces_a_listing_error(monkeypatch, capsys, tmp_path):
    from commitron.providers import ProviderError

    cli = _models_env(monkeypatch, tmp_path, "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")

    def boom(*args, **kwargs):
        raise ProviderError("AI provider returned HTTP 401: invalid key")

    monkeypatch.setattr("commitron.providers._request_json", boom)
    assert cli.main(["models"]) == 1
    assert "401" in capsys.readouterr().out


def test_models_set_saves_the_picked_model(monkeypatch, capsys, tmp_path):
    cli = _models_env(monkeypatch, tmp_path, "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    _fake_listing(monkeypatch, {"data": [{"id": "a-model"}, {"id": "b-model"}]})

    saved = {}
    monkeypatch.setattr(cli, "save_config", lambda cfg: saved.update(cfg))

    class FakeStdin:
        def isatty(self):
            return True

    monkeypatch.setattr(cli.sys, "stdin", FakeStdin())
    monkeypatch.setattr(cli.Prompt, "ask", staticmethod(lambda *a, **k: "2"))

    assert cli.main(["models", "--set"]) == 0
    assert saved["model"] == "b-model"
    assert saved["provider"] == "openai"


def test_models_set_accepts_an_exact_model_id(monkeypatch, capsys, tmp_path):
    cli = _models_env(monkeypatch, tmp_path, "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    _fake_listing(monkeypatch, {"data": [{"id": "a-model"}]})

    saved = {}
    monkeypatch.setattr(cli, "save_config", lambda cfg: saved.update(cfg))

    class FakeStdin:
        def isatty(self):
            return True

    monkeypatch.setattr(cli.sys, "stdin", FakeStdin())
    monkeypatch.setattr(cli.Prompt, "ask", staticmethod(lambda *a, **k: "gpt-4.1"))
    assert cli.main(["models", "--set"]) == 0
    assert saved["model"] == "gpt-4.1"


def test_models_is_a_real_subcommand():
    """Guard against the known_commands drift bug.

    The command list used to be a hardcoded set in main(). A command missing from
    it was folded into `commit`, so `commitron models` failed with
    'unrecognized arguments'. Deriving the set from the parser removes the class
    of bug; this asserts models is registered and parses as itself.
    """
    import argparse
    from commitron import cli

    parser = cli._parser()
    subparsers = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)][0]
    assert "models" in subparsers.choices
    assert parser.parse_args(["models"]).command == "models"
    assert parser.parse_args(["models", "--filter", "x"]).filter_text == "x"
    assert parser.parse_args(["models", "--set"]).choose is True