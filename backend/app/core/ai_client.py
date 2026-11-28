"""AI client wrapper — supports ZhipuAI GLM and DeepSeek.

Configuration is read lazily from os.environ at each call so that
runtime settings changes (via PUT /settings/ai-api) take effect
immediately without restarting the process.

Env vars:
  AI_PROVIDER   — "zhipuai" (default) | "deepseek"
  GLM_API_KEY   — API key for the active provider
  GLM_MODEL     — model name, e.g. "glm-4-flash" or "deepseek-chat"
  AI_BASE_URL   — optional base URL override
"""
import os
import asyncio
from typing import AsyncIterator

_DEEPSEEK_BASE = "https://api.deepseek.com"


def _get_config() -> dict:
    """Read AI config from env at call time — never cached at module load.

    SECURITY: GLM_API_KEY is required from env. No hardcoded fallback.
    Raises ValueError at call time if missing so the failure is explicit.
    """
    api_key = os.getenv("GLM_API_KEY", "").strip()
    if not api_key:
        raise ValueError(
            "GLM_API_KEY environment variable is not set. "
            "Configure it via host .env / docker-compose (never hardcode in source)."
        )
    return {
        "provider": os.getenv("AI_PROVIDER", "zhipuai"),
        "api_key": api_key,
        "model": os.getenv("GLM_MODEL", "glm-5.3-flash"),
        "base_url": os.getenv("AI_BASE_URL", ""),
    }


# ── chat (non-streaming) ──────────────────────────────────────────────────────

async def chat(
    messages: list[dict],
    model: str | None = None,
    max_tokens: int = 4096,
    system_prompt: str | None = None,
    temperature: float | None = None,
) -> dict:
    """Non-streaming chat. Returns {content, model, usage}."""
    cfg = _get_config()
    effective_model = model or cfg["model"]

    full_messages = []
    if system_prompt:
        full_messages.append({"role": "system", "content": system_prompt})
    full_messages.extend(messages)

    if cfg["provider"] == "deepseek":
        return await _chat_deepseek(
            cfg["api_key"], cfg["base_url"], effective_model,
            full_messages, max_tokens, temperature,
        )
    else:
        return await _chat_glm(
            cfg["api_key"], effective_model,
            full_messages, max_tokens, temperature,
        )


async def _chat_glm(api_key, model, messages, max_tokens, temperature):
    def _call():
        from zhipuai import ZhipuAI
        client = ZhipuAI(api_key=api_key)
        extra = {}
        if temperature is not None:
            extra["temperature"] = temperature
        return client.chat.completions.create(
            model=model, messages=messages, max_tokens=max_tokens, **extra,
        )

    resp = await asyncio.get_event_loop().run_in_executor(None, _call)
    return {
        "content": resp.choices[0].message.content or "",
        "model": resp.model,
        "usage": {
            "input_tokens": resp.usage.prompt_tokens,
            "output_tokens": resp.usage.completion_tokens,
            "total_tokens": resp.usage.total_tokens,
        },
    }


async def _chat_deepseek(api_key, base_url, model, messages, max_tokens, temperature):
    import httpx

    url = (base_url or _DEEPSEEK_BASE) + "/chat/completions"
    payload: dict = {"model": model, "messages": messages, "max_tokens": max_tokens}
    if temperature is not None:
        payload["temperature"] = temperature

    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            url, json=payload,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        )
        resp.raise_for_status()
        data = resp.json()

    choice = data["choices"][0]
    usage = data.get("usage", {})
    return {
        "content": choice["message"]["content"] or "",
        "model": data.get("model", model),
        "usage": {
            "input_tokens": usage.get("prompt_tokens", 0),
            "output_tokens": usage.get("completion_tokens", 0),
            "total_tokens": usage.get("total_tokens", 0),
        },
    }


# ── chat_stream ───────────────────────────────────────────────────────────────

async def chat_stream(
    messages: list[dict],
    model: str | None = None,
    max_tokens: int = 4096,
    system_prompt: str | None = None,
) -> AsyncIterator[str]:
    """Streaming chat — yields text chunks."""
    cfg = _get_config()
    effective_model = model or cfg["model"]

    full_messages = []
    if system_prompt:
        full_messages.append({"role": "system", "content": system_prompt})
    full_messages.extend(messages)

    if cfg["provider"] == "deepseek":
        async for chunk in _chat_stream_deepseek(
            cfg["api_key"], cfg["base_url"], effective_model, full_messages, max_tokens
        ):
            yield chunk
    else:
        async for chunk in _chat_stream_glm(
            cfg["api_key"], effective_model, full_messages, max_tokens
        ):
            yield chunk


async def _chat_stream_glm(api_key, model, messages, max_tokens):
    import queue as _queue

    q: _queue.Queue = _queue.Queue()

    def _call():
        from zhipuai import ZhipuAI
        client = ZhipuAI(api_key=api_key)
        stream = client.chat.completions.create(
            model=model, messages=messages, max_tokens=max_tokens, stream=True,
        )
        for chunk in stream:
            delta = chunk.choices[0].delta.content
            if delta:
                q.put(delta)
        q.put(None)

    loop = asyncio.get_event_loop()
    loop.run_in_executor(None, _call)

    while True:
        chunk = await loop.run_in_executor(None, q.get)
        if chunk is None:
            break
        yield chunk


async def _chat_stream_deepseek(api_key, base_url, model, messages, max_tokens):
    import httpx
    import json

    url = (base_url or _DEEPSEEK_BASE) + "/chat/completions"
    payload = {"model": model, "messages": messages, "max_tokens": max_tokens, "stream": True}

    async with httpx.AsyncClient(timeout=120) as client:
        async with client.stream(
            "POST", url, json=payload,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        ) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line.startswith("data: "):
                    continue
                data = line[6:]
                if data == "[DONE]":
                    break
                try:
                    obj = json.loads(data)
                    delta = obj["choices"][0]["delta"].get("content", "")
                    if delta:
                        yield delta
                except Exception:
                    pass
