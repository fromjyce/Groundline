"""Round-robin key pool: rotation, failover on rate limit, and the configuration error."""

from __future__ import annotations

import pytest
from openai import RateLimitError

from groundline.adapters import dispatch
from groundline.adapters.base import ModelResponse


def _limited() -> RateLimitError:
    exc = RateLimitError.__new__(RateLimitError)  # no HTTP response needed: only the type matters here
    Exception.__init__(exc, "daily cap")
    return exc


@pytest.fixture(autouse=True)
def _fresh_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dispatch, "_next", {})
    monkeypatch.setattr(dispatch, "_cooling", {})
    monkeypatch.setenv("T_URL", "https://example.invalid/v1")
    monkeypatch.setenv("T_KEY", "key-a")
    monkeypatch.setenv("T_KEY_2", "key-b")
    monkeypatch.delenv("T_KEY_3", raising=False)


MODEL = {"provider": "openai_compat", "model": "m", "base_url_env": "T_URL", "api_key_env": "T_KEY"}


def test_keys_rotate_and_fail_over(monkeypatch: pytest.MonkeyPatch) -> None:
    used: list[str] = []

    def fake(base_url: str, key: str, model: str, prompt: str, png: bytes, params: object) -> ModelResponse:
        used.append(key)
        if key == "key-a" and len(used) > 2:
            raise _limited()
        return ModelResponse(text="ANSWER: yes")

    monkeypatch.setattr(dispatch, "call_openai_compat", fake)
    assert dispatch.key_pool("T_KEY") == ["key-a", "key-b"]
    for _ in range(2):
        dispatch.invoke_model(MODEL, {}, "q", b"")
    assert used == ["key-a", "key-b"]
    dispatch.invoke_model(MODEL, {}, "q", b"")  # key-a now rate-limited → served by key-b
    assert used[2:] == ["key-a", "key-b"]
    dispatch.invoke_model(MODEL, {}, "q", b"")  # key-a cooling down: skipped
    assert used[4:] == ["key-b"]


def test_dead_key_fails_over_and_is_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    from openai import AuthenticationError

    used: list[str] = []

    def fake(base_url: str, key: str, model: str, prompt: str, png: bytes, params: object) -> ModelResponse:
        used.append(key)
        if key == "key-a":
            exc = AuthenticationError.__new__(AuthenticationError)
            Exception.__init__(exc, "invalid key")
            raise exc
        return ModelResponse(text="ANSWER: yes")

    monkeypatch.setattr(dispatch, "call_openai_compat", fake)
    for _ in range(3):
        assert dispatch.invoke_model(MODEL, {}, "q", b"").text == "ANSWER: yes"
    assert used == ["key-a", "key-b", "key-b", "key-b"]  # tried once, then skipped


def test_all_keys_limited_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake(*_: object) -> ModelResponse:
        raise _limited()

    monkeypatch.setattr(dispatch, "call_openai_compat", fake)
    with pytest.raises(RateLimitError):
        dispatch.invoke_model(MODEL, {}, "q", b"")


def test_missing_key_is_a_configuration_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("T_KEY")
    monkeypatch.delenv("T_KEY_2")
    with pytest.raises(dispatch.ProviderConfigurationError):
        dispatch.invoke_model(MODEL, {}, "q", b"")
