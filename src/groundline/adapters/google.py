"""Google Gemini image adapter using the public generateContent HTTP API."""

from __future__ import annotations

import base64
import json
import time
import urllib.parse
import urllib.request

from groundline.adapters.base import ModelResponse


def call_google(api_url: str, api_key: str, model: str, prompt: str, png: bytes) -> ModelResponse:
    started = time.monotonic()
    model_name = urllib.parse.quote(model, safe="")
    key = urllib.parse.quote(api_key)
    url = f"{api_url.rstrip('/')}/models/{model_name}:generateContent?key={key}"
    parts: list[dict[str, object]] = [{"text": prompt}]
    if png:
        parts.append({"inline_data": {"mime_type": "image/png", "data": base64.b64encode(png).decode("ascii")}})
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": parts,
            }
        ],
    }
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"content-type": "application/json"},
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
