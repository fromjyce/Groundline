from __future__ import annotations

import base64
import time
from typing import Any, cast

from groundline.adapters.base import ModelResponse

ATTEMPTS = 8
MAX_RATE_WAIT_S = 75.0


def _retry_after(exc: Exception) -> float:
    """Seconds the provider asks us to wait (Retry-After header), default 20 s, floor 1 s."""
    response = getattr(exc, "response", None)
    raw = response.headers.get("retry-after") if response is not None else None
    try:
        return max(1.0, float(raw)) if raw is not None else 20.0
    except ValueError:
        return 20.0


def call_openai_compat(
    base_url: str,
    api_key: str,
    model: str,
    prompt: str,
    png: bytes,
    params: dict[str, object],
    attempts: int = ATTEMPTS,
) -> ModelResponse:
    """Call an OpenAI-compatible vision endpoint with the supplied exact-size PNG. Batch collection retries
    (`attempts`); interactive callers pass attempts=1."""
    try:
        from openai import APIStatusError, OpenAI
    except ImportError as exc:
        raise RuntimeError("OpenAI-compatible adapter requires the optional 'openai' package") from exc
    client = OpenAI(base_url=base_url, api_key=api_key, timeout=90.0, max_retries=0)
    encoded = base64.b64encode(png).decode("ascii")
    started = time.monotonic()
    for attempt in range(attempts):
        try:
            result = client.chat.completions.create(
                model=model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are reading a process schematic. Use only what is drawn.",
                    },
                    {
                        "role": "user",
                        "content": (
                            [{"type": "text", "text": prompt}]
                            if not png
                            else [
                                {"type": "text", "text": prompt},
                                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{encoded}"}},
                            ]
                        ),
                    },
                ],
                **cast(dict[str, Any], params),
            )
            text = result.choices[0].message.content or ""
            usage = getattr(result, "usage", None)
            return ModelResponse(
                text=text,
                input_tokens=getattr(usage, "prompt_tokens", 0),
                output_tokens=getattr(usage, "completion_tokens", 0),
                latency_ms=int((time.monotonic() - started) * 1000),
            )
        except APIStatusError as exc:
            # 4xx other than 429 (bad key, unknown model, bad request) will not succeed on retry.
            if 400 <= exc.status_code < 500 and exc.status_code != 429:
                raise
            if exc.status_code == 429:
                wait = _retry_after(exc)
                # Per-minute token limits reset quickly: wait them out. Daily limits do not: stop.
                if wait > MAX_RATE_WAIT_S or attempt == attempts - 1:
                    raise
                time.sleep(wait)
                continue
            if attempt == attempts - 1:
                raise
            time.sleep(2**attempt)
        except Exception:
            if attempt == attempts - 1:
                raise
            time.sleep(2**attempt)
    raise RuntimeError("unreachable")
