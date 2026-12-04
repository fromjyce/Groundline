from __future__ import annotations

import base64
import time
from typing import Any, cast

from groundline.adapters.base import ModelResponse


def call_openai_compat(
    base_url: str,
    api_key: str,
    model: str,
    prompt: str,
    png: bytes,
    params: dict[str, object],
) -> ModelResponse:
    """Call an OpenAI-compatible vision endpoint with the supplied exact-size PNG."""
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise RuntimeError("OpenAI-compatible adapter requires the optional 'openai' package") from exc
    client = OpenAI(base_url=base_url, api_key=api_key)
    encoded = base64.b64encode(png).decode("ascii")
    started = time.monotonic()
    for attempt in range(4):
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
        except Exception:
            if attempt == 3:
                raise
            time.sleep(2**attempt)
    raise RuntimeError("unreachable")
