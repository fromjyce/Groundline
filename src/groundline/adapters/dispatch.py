"""Provider routing shared by live evaluation and blind necessity checks."""

from __future__ import annotations

import os
from typing import Any

from groundline.adapters.anthropic import call_anthropic
from groundline.adapters.base import ModelResponse
from groundline.adapters.google import call_google
from groundline.adapters.openai_compat import call_openai_compat


class ProviderConfigurationError(RuntimeError):
    """A provider is selected but its local endpoint or credential is absent."""


def invoke_model(
    model: dict[str, Any],
    defaults: dict[str, Any],
    prompt: str,
    image: bytes,
) -> ModelResponse:
    """Call one configured provider without logging or persisting credentials."""
    provider = str(model.get("provider", "openai_compat"))
    model_id = str(model.get("model", model.get("name", "")))
    params = dict(defaults.get("params", {}))
    params.update(model.get("params", {}))
    if provider == "openai_compat":
        base_env = str(model.get("base_url_env", defaults.get("base_url_env", "")))
        key_env = str(model.get("api_key_env", defaults.get("api_key_env", "")))
        base_url, api_key = os.environ.get(base_env, ""), os.environ.get(key_env, "")
        if not base_url or not api_key:
            raise ProviderConfigurationError(f"model '{model_id}' has no configured OpenAI-compatible endpoint/key")
        return call_openai_compat(base_url, api_key, model_id, prompt, image, params)
    if provider == "anthropic":
        url_env = str(model.get("api_url_env", "ANTHROPIC_API_URL"))
        key_env = str(model.get("api_key_env", "ANTHROPIC_API_KEY"))
        api_url, api_key = os.environ.get(url_env, ""), os.environ.get(key_env, "")
        if not api_url or not api_key:
            raise ProviderConfigurationError(f"model '{model_id}' has no configured Anthropic endpoint/key")
        return call_anthropic(api_url, api_key, model_id, prompt, image, params)
    if provider == "google":
        url_env = str(model.get("api_url_env", "GOOGLE_API_URL"))
        key_env = str(model.get("api_key_env", "GOOGLE_API_KEY"))
        api_url, api_key = os.environ.get(url_env, ""), os.environ.get(key_env, "")
        if not api_url or not api_key:
            raise ProviderConfigurationError(f"model '{model_id}' has no configured Google endpoint/key")
        return call_google(api_url, api_key, model_id, prompt, image)
    raise ValueError(f"unsupported provider '{provider}'")
