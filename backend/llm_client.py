"""
Shared Groq JSON LLM caller with per-expert model routing and automatic 429 fallback.
"""

import json
import os
import time
from typing import Any, Dict, List

FALLBACK_MODELS: List[str] = [
    "qwen/qwen3.8-27b",
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
]


def call_json_llm(
    client,
    prompt: str,
    primary_model: str | None = None,
    temperature: float = 0.0,
    max_tokens: int = 900,
) -> Dict[str, Any]:
    """
    Call Groq chat completions expecting JSON output, with automatic fallback
    across available models on transient 429 rate limits or JSON errors.
    """
    env_override = os.getenv("GROQ_MODEL")
    first = primary_model or env_override or FALLBACK_MODELS[0]
    ordered_models = [first] + [m for m in FALLBACK_MODELS if m != first]

    last_err: Exception | None = None
    for idx, model in enumerate(ordered_models):
        try:
            kwargs: Dict[str, Any] = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "response_format": {"type": "json_object"},
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            if model.startswith("openai/gpt-oss"):
                kwargs["reasoning_effort"] = "low"
                kwargs["max_tokens"] = max(max_tokens, 1100)

            res = client.chat.completions.create(**kwargs)
            content = res.choices[0].message.content or "{}"
            return json.loads(content)
        except Exception as e:
            last_err = e
            err_str = str(e).lower()
            if "429" in err_str or "rate_limit" in err_str:
                time.sleep(0.4 * (idx + 1))
                continue
            # Also try next model on transient JSON validation failure
            if "json" in err_str or "400" in err_str:
                continue
            raise e

    if last_err:
        raise last_err
    return {}
