"""Google Gemini image adapter using the public generateContent HTTP API."""

from __future__ import annotations

import base64
import json
import time
import urllib.parse
import urllib.request
from typing import cast

from groundline.adapters.base import ModelResponse


def call_google(
    api_url: str, api_key: str, model: str, prompt: str, png: bytes, params: dict[str, object] | None = None
) -> ModelResponse:
    started = time.monotonic()
    model_name = urllib.parse.quote(model, safe="")
    url = f"{api_url.rstrip('/')}/models/{model_name}:generateContent"  # key goes in a header, never the URL
    parts: list[dict[str, object]] = [{"text": prompt}]
    if png:
        parts.append({"inline_data": {"mime_type": "image/png", "data": base64.b64encode(png).decode("ascii")}})
    params = params or {}
    config: dict[str, object] = {}
    if "temperature" in params:
        config["temperature"] = float(cast(float, params["temperature"]))
    if "seed" in params:
        config["seed"] = int(cast(int, params["seed"]))
    tokens = params.get("max_tokens", params.get("max_completion_tokens"))
    if tokens is not None:
        config["maxOutputTokens"] = int(cast(int, tokens))
    payload: dict[str, object] = {"contents": [{"role": "user", "parts": parts}]}
    if config:
        payload["generationConfig"] = config
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"content-type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        data = json.loads(response.read())
    candidates = data.get("candidates", [])
    text = ""
    if candidates:
        text = "".join(
            part.get("text", "") for part in candidates[0].get("content", {}).get("parts", []) if "text" in part
        )
    usage = data.get("usageMetadata", {})
    return ModelResponse(
        text=text,
        input_tokens=int(usage.get("promptTokenCount", 0)),
        output_tokens=int(usage.get("candidatesTokenCount", 0)),
        latency_ms=int((time.monotonic() - started) * 1000),
    )
