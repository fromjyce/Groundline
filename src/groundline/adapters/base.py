from __future__ import annotations

from pydantic import BaseModel


class ModelResponse(BaseModel):
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
