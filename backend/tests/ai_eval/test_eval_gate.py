"""L4 评测门禁：读 latest.json → 8 项确定性指标 → 断言门槛 → 写 latest.md

前置：先在容器内跑 `python -m tests.ai_eval.run` 生成 reports/latest.json。
评测执行（真实 GLM，分钟级）与门禁断言（秒级）分离：夜间跑 run，CI 跑 gate。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.ai_eval.scorers import render_markdown, score_all

REPORTS = Path(__file__).parent / "reports"

pytestmark = pytest.mark.ai_eval


@pytest.fixture(scope="module")
def eval_data():
    latest = REPORTS / "latest.json"
    if not latest.exists():
        pytest.skip("无评测数据：先运行 python -m tests.ai_eval.run")
    payload = json.loads(latest.read_text(encoding="utf-8"))
    known_raw = json.loads((REPORTS / "known_endpoints.json").read_text(encoding="utf-8"))
    known = {m: set(eps) for m, eps in known_raw.items()}
    return payload, known


def test_eval_gate(eval_data):
    payload, known = eval_data
    records = payload["records"]
    assert records, "评测记录为空"

    results = score_all(records, known, usage_total=payload.get("usage_total"))
    meta = {"run_id": payload["run_id"], "n_records": payload["n_records"],
            "n_per_sample": payload["n_per_sample"], "dataset": payload["dataset"]}
    md = render_markdown(results, meta)
    (REPORTS / "latest.md").write_text(md, encoding="utf-8")
    print("\n" + md)

    failed = [r for r in results if not r["passed"]]
    assert not failed, "L4 门禁未达标:\n" + "\n".join(
        f"  {r['metric']}: value={r['value']} threshold={r['threshold']} | {r['detail']}"
        for r in failed)
