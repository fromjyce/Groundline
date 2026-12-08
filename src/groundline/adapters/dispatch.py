"""Provider routing shared by live evaluation and blind necessity checks."""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from typing import Any

from groundline.adapters.anthropic import call_anthropic
from groundline.adapters.base import ModelResponse
from groundline.adapters.google import call_google
from groundline.adapters.openai_compat import call_openai_compat


class ProviderConfigurationError(RuntimeError):
    """A provider is selected but its local endpoint or credential is absent."""


MAX_POOL_KEYS = 8
KEY_COOLDOWN_S = 900.0  # a key that hit a long (daily) rate limit is skipped this long
DEAD_KEY_COOLDOWN_S = 86_400.0  # a key the provider refused (revoked/expired/no access) is skipped for a day
_next: dict[str, int] = {}
_cooling: dict[tuple[str, int], float] = {}


def key_pool(key_env: str) -> list[str]:
    """Keys for one provider: KEY_ENV, then KEY_ENV_2 … KEY_ENV_8 (e.g. Groq keys from different orgs, each
    with its own daily token cap). Values are never logged; callers see only how many there are."""
    names = [key_env, *(f"{key_env}_{i}" for i in range(2, MAX_POOL_KEYS + 1))]
    return [v for v in (os.environ.get(n, "").strip() for n in names) if v]


def _call_with_pool(pool: str, keys: list[str], model_id: str, call: Callable[[str], ModelResponse]) -> ModelResponse:
    """Round-robin across keys; on a rate limit the call long-waits on, try the next key. Responses are
    cached by (provider, model, prompt, image, params), never by key, so which key served a call does not
    change any result."""
    from openai import AuthenticationError, PermissionDeniedError, RateLimitError

    start = _next.get(pool, 0)
    _next[pool] = start + 1
    last: Exception | None = None
    now = time.monotonic()
    order = [(start + i) % len(keys) for i in range(len(keys))]
    ready = [i for i in order if _cooling.get((pool, i), 0.0) <= now] or order
    for index in ready:
        try:
            return call(keys[index])
        except RateLimitError as exc:
            _cooling[(pool, index)] = time.monotonic() + KEY_COOLDOWN_S
            last = exc
        except (AuthenticationError, PermissionDeniedError) as exc:
            _cooling[(pool, index)] = time.monotonic() + DEAD_KEY_COOLDOWN_S
            last = exc
    assert last is not None
    raise last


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
        base_url, keys = os.environ.get(base_env, ""), key_pool(key_env)
        if not base_url or not keys:
            raise ProviderConfigurationError(f"model '{model_id}' has no configured OpenAI-compatible endpoint/key")
        return _call_with_pool(
            key_env, keys, model_id, lambda key: call_openai_compat(base_url, key, model_id, prompt, image, params)
        )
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
        return call_google(api_url, api_key, model_id, prompt, image, params)
    raise ValueError(f"unsupported provider '{provider}'")
