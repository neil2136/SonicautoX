"""L4 评测运行器：真实 GLM 跑评测集 → reports/run_<ts>.jsonl + latest.jsonl

用法（容器内）：
    python -m tests.ai_eval.run                 # N=1，并发 3
    EVAL_N=3 EVAL_CONCURRENCY=2 python -m tests.ai_eval.run

真实链路：不 patch LLM/工具/RAG（真实 GLM + 真实端点库 + 真实 chroma），
仅给 get_llm 注入 usage callback 采集 token（EV-08），不干预行为。
单样本 300s 硬熔断，单样本失败不拖垮整轮。
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml
from sqlalchemy import select

from app.core import suite_agent
from app.core.database import AsyncSessionLocal
from app.models.firewall_api import FirewallEndpoint

HERE = Path(__file__).parent
REPORTS = HERE / "reports"
SAMPLE_TIMEOUT_S = 300


async def _snapshot_endpoints() -> dict[str, set[str]]:
    """EV-01 比基准：active 端点 {method: {endpoint, ...}}。"""
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(select(FirewallEndpoint.method, FirewallEndpoint.endpoint)
                                 .where(FirewallEndpoint.is_active == True))).all()  # noqa: E712
    known: dict[str, set[str]] = {}
    for m, e in rows:
        known.setdefault(m.upper(), set()).add(e)
    return known


def _summarize_events(events: list[dict]) -> dict:
    out = {"classified_type": None, "first_validation_valid": None,
           "tool_trace": None, "done": None, "done_valid": None,
           "errors": [], "warnings": []}
    for e in events:
        kind = e.get("event")
        if kind == "classified":
            out["classified_type"] = e.get("test_type")
        elif kind == "validation" and out["first_validation_valid"] is None:
            out["first_validation_valid"] = e.get("valid")
        elif kind == "done":
            out["done"] = {k: e.get(k) for k in ("files", "manifest", "test_type", "module")}
            out["done_valid"] = e.get("valid")
            out["tool_trace"] = e.get("tool_trace") or []
        elif kind == "error":
            out["errors"].append(f"{e.get('stage')}:{e.get('message', '')[:120]}")
        elif kind == "warning":
            out["warnings"].append(f"{e.get('stage')}:{e.get('message', '')[:80]}")
    return out


def _patch_llm_with_usage():
    """给 get_llm 注入 UsageMetadataCallbackHandler（若 langchain-core 支持）。"""
    try:
        from langchain_core.callbacks import UsageMetadataCallbackHandler
    except ImportError:
        return None
    handler = UsageMetadataCallbackHandler()
    orig = suite_agent.get_llm

    def patched(model=None, temperature=None, reasoning_effort=None):
        llm = orig(model=model, temperature=temperature, reasoning_effort=reasoning_effort)
        try:
            llm.callbacks = [handler]
        except Exception:
            object.__setattr__(llm, "callbacks", [handler])
        return llm

    suite_agent.get_llm = patched
    return handler


def _usage_of(handler) -> dict | None:
    if handler is None:
        return None
    try:
        total_in = sum(u.get("input_tokens", 0) for u in handler.usage_metadata.values())
        total_out = sum(u.get("output_tokens", 0) for u in handler.usage_metadata.values())
        return {"input": total_in, "output": total_out, "total": total_in + total_out}
    except Exception:
        return None


async def _run_one(sample: dict, run_idx: int, sem: asyncio.Semaphore) -> dict:
    rec = {"sample_id": sample["id"], "sample_type": sample["type"],
           "expected_type": sample.get("expected_type"), "run_idx": run_idx}
    async with sem:
        t0 = time.monotonic()
        deadline = t0 + SAMPLE_TIMEOUT_S
        agen = _agen(sample["requirement"])
        events: list[dict] = []
        try:
            while True:  # wait_for 不能包异步生成器，逐 chunk 用剩余预算限时
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise asyncio.TimeoutError(f"sample exceeded {SAMPLE_TIMEOUT_S}s")
                try:
                    events.append(await asyncio.wait_for(agen.__anext__(), timeout=remaining))
                except StopAsyncIteration:
                    break
            rec.update(_summarize_events(events))
        except Exception as e:
            rec["errors"] = [f"runner:{type(e).__name__}:{str(e)[:200]}"]
        finally:
            await agen.aclose()
        rec["latency_s"] = round(time.monotonic() - t0, 1)
    return rec


async def _agen(requirement: str):
    async for e in suite_agent.run_generation_events(None, requirement):
        yield e


async def main():
    n_runs = int(os.getenv("EVAL_N", "1"))
    concurrency = int(os.getenv("EVAL_CONCURRENCY", "3"))
    dataset_path = HERE / "dataset" / os.getenv("EVAL_DATASET", "core.yaml")
    samples = yaml.safe_load(dataset_path.read_text(encoding="utf-8"))["samples"]

    known = await _snapshot_endpoints()
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "known_endpoints.json").write_text(
        json.dumps({m: sorted(eps) for m, eps in known.items()}, ensure_ascii=False, indent=1),
        encoding="utf-8")

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    sem = asyncio.Semaphore(concurrency)
    tasks = [_run_one(s, i, sem) for s in samples for i in range(n_runs)]
    print(f"[eval] {len(samples)} samples × N={n_runs}, concurrency={concurrency}")
    # 并发下按样本归属 token 不可行（全局工厂+共享 callback），整轮采集一次算均值
    handler = _patch_llm_with_usage()
    records = await asyncio.gather(*tasks)
    usage_total = _usage_of(handler)

    payload = {"run_id": run_id, "dataset": dataset_path.name, "n_per_sample": n_runs,
               "n_records": len(records), "usage_total": usage_total, "records": records}
    out = REPORTS / f"run_{run_id}.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    (REPORTS / "latest.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    done_n = sum(1 for r in records if r.get("done"))
    err_n = sum(1 for r in records if r.get("errors"))
    lats = sorted(r["latency_s"] for r in records if r.get("latency_s"))
    print(f"[eval] done={done_n}/{len(records)} errors={err_n} "
          f"latency p50={lats[len(lats)//2] if lats else '-'}s max={lats[-1] if lats else '-'}s")
    print(f"[eval] report -> {out}")


if __name__ == "__main__":
    asyncio.run(main())
