"""LangChain-based LLM factory — replaces the raw zhipuai SDK path.

Uses ChatOpenAI over Zhipu's OpenAI-compatible endpoint so the same
client can drive plain chat, structured output and tool-calling agents.

Config is read from env at call time (consistent with ai_client._get_config)
so runtime settings changes via PUT /settings/ai-api take effect immediately.

Env vars:
  AI_PROVIDER   — "zhipuai" (default) | "deepseek"
  GLM_API_KEY   — required, no hardcoded fallback
  GLM_MODEL     — default "glm-5.3-flash"
  AI_BASE_URL   — default https://open.bigmodel.cn/api/paas/v4
"""
from __future__ import annotations

import os
from functools import lru_cache

from langchain_openai import ChatOpenAI


def _llm_config() -> dict:
    """Read AI config from env at call time. Raises if GLM_API_KEY missing."""
    api_key = os.getenv("GLM_API_KEY", "").strip()
    if not api_key:
        raise ValueError(
            "GLM_API_KEY environment variable is not set. "
            "Configure it via host .env / docker-compose (never hardcode)."
        )
    provider = os.getenv("AI_PROVIDER", "zhipuai")
    default_base = (
        "https://api.deepseek.com"
        if provider == "deepseek"
        else "https://open.bigmodel.cn/api/paas/v4"
    )
    return {
        "api_key": api_key,
        "base_url": os.getenv("AI_BASE_URL", "") or default_base,
        "model": os.getenv("GLM_MODEL", "glm-5.3-flash"),
        "temperature": float(os.getenv("AI_TEMPERATURE", "0.2")),
    }


def get_llm(
    model: str | None = None,
    temperature: float | None = None,
    reasoning_effort: str | None = None,
) -> ChatOpenAI:
    """Return a fresh ChatOpenAI client.

    A new instance is created each call so env-based runtime config
    (e.g. GLM_MODEL change via settings endpoint) takes effect.

    request_timeout caps any single LLM HTTP call at 180s so a hung socket
    (智谱 API 偶发抖动 / 长输出) cannot stall the SSE pipeline indefinitely.

    reasoning_effort: GLM-5.x always-on thinking cannot be disabled, but its
    depth is selectable via "low" / "high" / "max" (model default is "max").
    Template-filling calls (classify/generate) use "low" — measured 21s vs
    162s at "max" for the same structured suite. Leave None to keep the
    model default (used by callers that genuinely need deep reasoning).
    An env override AI_REASONING_EFFORT applies when the arg is None.
    """
    cfg = _llm_config()
    effort = reasoning_effort or os.getenv("AI_REASONING_EFFORT", "").strip() or None
    kwargs = dict(
        model=model or cfg["model"],
        api_key=cfg["api_key"],
        base_url=cfg["base_url"],
        temperature=cfg["temperature"] if temperature is None else temperature,
        request_timeout=180,
    )
    if effort:
        kwargs["reasoning_effort"] = effort
    return ChatOpenAI(**kwargs)


@lru_cache(maxsize=1)
def get_embeddings():
    """Return an embeddings client.

    Default: Zhipu embedding-3 (online). If EMBEDDING_PROVIDER=local,
    falls back to Chroma's built-in ONNX embedding (offline, no API key
    needed) — used when the Zhipu account has no balance or no network.
    """
    provider = os.getenv("EMBEDDING_PROVIDER", "zhipu").lower()
    if provider == "local":
        from langchain_community.embeddings import FakeEmbeddings
        # 384-dim matches Chroma's default ONNX model (all-MiniLM-L6-v2).
        return FakeEmbeddings(size=384)

    cfg = _llm_config()
    from langchain_openai import OpenAIEmbeddings

    return OpenAIEmbeddings(
        model=os.getenv("GLM_EMBEDDING_MODEL", "embedding-3"),
        api_key=cfg["api_key"],
        base_url=cfg["base_url"],
        # Zhipu embedding-3 caps a single batch at 64 inputs.
        chunk_size=32,
    )


# ── tolerant structured output (GLM wraps JSON in fences by default) ──────
import asyncio as _aio
import json as _json
import logging as _logging
import re as _re
import time as _time

_structured_logger = _logging.getLogger("llm.structured")

_FENCE_RE = _re.compile(r"```(?:json)?\s*(.*?)```", _re.DOTALL | _re.IGNORECASE)

# Default outer timeout. Generate/repair emit 3 full files and take ~160s,
# so callers pass a larger timeout explicitly; classify (short output) uses
# this default.
_STRUCTURED_TIMEOUT_S = 180


async def ainvoke_structured(llm, schema, messages, timeout: float = _STRUCTURED_TIMEOUT_S):
    """Invoke the model and return a validated `schema` instance.

    Primary path is OpenAI function_calling (GLM returns clean tool args).
    Fallback: plain completion -> strip ```json fences -> parse -> validate.

    Bounded ValidationError retry (cli-hard / multi-cmd scenarios): both the
    function_calling path and the plain fallback wrap model_validate; if
    Pydantic reports missing required fields (model dropped summary or
    merged manifest.module into top level), we append a correction HumanMessage
    listing the missing fields and retry ONCE. JSONDecodeError / TimeoutError /
    other exceptions propagate unchanged — they indicate a transport failure,
    not a correctable omission.

    The whole loop is wrapped in asyncio.wait_for so a stuck socket cannot
    stall the calling SSE pipeline — caller (suite_agent / endpoint) treats
    TimeoutError as a normal error event instead of hanging forever.
    """
    from pydantic import ValidationError as _PydanticVE
    from langchain_core.messages import HumanMessage as _HumanMsg

    max_attempts = 2
    working = list(messages)

    async def _try_fc():
        t0 = _time.monotonic()
        result = await llm.with_structured_output(
            schema, method="function_calling"
        ).ainvoke(working)
        if result is None:
            raise ValueError(
                "function_calling returned None (model emitted reasoning "
                "but no structured tool arguments)"
            )
        _structured_logger.info(
            "structured output via function_calling ok in %.1fs (schema=%s)",
            _time.monotonic() - t0, schema.__name__,
        )
        return result

    async def _try_plain():
        t1 = _time.monotonic()
        raw = await llm.ainvoke(working)
        text = getattr(raw, "content", None) or str(raw)
        m = _FENCE_RE.search(text)
        candidate = m.group(1).strip() if m else text.strip()
        parsed = schema.model_validate(_json.loads(candidate))
        _structured_logger.info(
            "structured output via plain fallback ok in %.1fs",
            _time.monotonic() - t1,
        )
        return parsed

    def _missing_fields(ve: _PydanticVE) -> list[str]:
        return sorted({
            ".".join(loc) if isinstance(loc, tuple) else str(loc)
            for err in ve.errors()
            for loc in (err.get("loc") or [])
            if err.get("type") == "missing"
        })

    async def _attempt_once() -> object:
        """Run one fc→plain cycle. Raises ValidationError on bad schema,
        other exceptions (JSONDecodeError, TimeoutError, ValueError=None)
        propagate as-is."""
        try:
            return await _try_fc()
        except _PydanticVE:
            # fc path returned a partial object — fall through to plain.
            pass
        except Exception as e:
            # None / transport / timeout — not schema-related, go plain.
            _structured_logger.warning(
                "function_calling failed (%s: %s); trying plain-completion fallback",
                type(e).__name__, str(e)[:200],
            )
        # Plain completion fallback.
        return await _try_plain()

    async def _loop():
        for attempt in range(1, max_attempts + 1):
            try:
                return await _attempt_once()
            except _PydanticVE as ve:
                missing = _missing_fields(ve)
                _structured_logger.warning(
                    "ValidationError (attempt %d/%d): missing=[%s]",
                    attempt, max_attempts, ", ".join(missing) or str(ve)[:120],
                )
                if attempt >= max_attempts:
                    raise
                hint = (
                    "你输出的 JSON 缺少以下必填字段（请全部补全后重新输出完整 JSON，"
                    "且 manifest 是嵌套对象不要把它的字段平铺到顶层）:\n"
                    + (", ".join(missing) if missing else str(ve)[:300])
                )
                working.append(_HumanMsg(content=hint))
                continue
            # non-ValidationError propagates out naturally — not retryable
        # Unreachable — loop always returns or raises
        raise RuntimeError("ainvoke_structured: unreachable fallthrough")

    return await _aio.wait_for(_loop(), timeout=timeout)
