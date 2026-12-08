"""Anthropic image adapter using the public HTTP API."""

from __future__ import annotations

import base64
import json
import time
import urllib.request
from typing import cast

from groundline.adapters.base import ModelResponse


def call_anthropic(
    api_url: str,
    api_key: str,
    model: str,
    prompt: str,
    png: bytes,
    params: dict[str, object],
) -> ModelResponse:
    started = time.monotonic()
    content: list[dict[str, object]] = [{"type": "text", "text": prompt}]
    if png:
        content.insert(
            0,
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/png",
                    "data": base64.b64encode(png).decode("ascii"),
                },
            },
        )
    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": content,
            }
        ],
        "max_tokens": int(cast(int, params.get("max_tokens", params.get("max_completion_tokens", 2048)))),
    }
    if "temperature" in params:
        payload["temperature"] = float(cast(float, params["temperature"]))
    request = urllib.request.Request(
        api_url,
        data=json.dumps(payload).encode(),
        headers={"x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        data = json.loads(response.read())
    text = "".join(part.get("text", "") for part in data.get("content", []) if part.get("type") == "text")
    usage = data.get("usage", {})
    return ModelResponse(
        text=text,
        input_tokens=int(cast(int, usage.get("input_tokens", 0))),
        output_tokens=int(cast(int, usage.get("output_tokens", 0))),
        latency_ms=int((time.monotonic() - started) * 1000),
    )
