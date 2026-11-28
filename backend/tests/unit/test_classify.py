"""L1 单元 · UT-01 / UT-02：CLASSIFY 契约与信息不足澄清。

UT-01 校验输出 schema（schema 层，纯 pydantic）。
UT-02 通过 monkeypatch 驱动真实 run_generation_events 的首段（无网络）。
"""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core import suite_agent
from app.core.suite_schemas import ResearchBrief, TestType

ALL_TYPES = ("api", "cli", "ui", "functional")


# ── UT-01 CLASSIFY 输出包含 test_type 字段 ───────────────────────────────
def test_ut01_brief_schema_has_test_type():
    assert "test_type" in ResearchBrief.model_fields

    brief = ResearchBrief(test_type="api", module="interfaces", ready_to_generate=True)
    assert brief.test_type == "api"


@pytest.mark.parametrize("t", ALL_TYPES)
def test_ut01_test_type_accepts_four_kinds(t):
    brief = ResearchBrief(test_type=t, module="interfaces", ready_to_generate=True)
    assert brief.test_type == t


def test_ut01_test_type_rejects_out_of_enum():
    with pytest.raises(ValidationError):
        ResearchBrief(test_type="banana", module="x", ready_to_generate=True)


# ── UT-02 信息不足触发 clarify，而非进入生成 ──────────────────────────────
@pytest.fixture
def classify_not_ready(monkeypatch):
    """把 LLM 全部替换为 Fake：classify 判定信息不足。"""
    monkeypatch.setattr(suite_agent, "get_llm", lambda **kw: object())

    async def fake_structured(llm, schema, messages, timeout=180):
        return ResearchBrief(
            test_type="api", module="unknown", ready_to_generate=False,
            clarifying_question="请说明目标 SonicOS 模块与测试类型。",
        )

    monkeypatch.setattr(suite_agent, "ainvoke_structured", fake_structured)


async def test_ut02_vague_requirement_yields_clarify(classify_not_ready):
    events = [e async for e in suite_agent.run_generation_events(None, "测试一下 X3")]
    names = [e["event"] for e in events]

    assert names[0] == "phase"
    assert events[0]["phase"] == "classify"
    assert names[-1] == "clarify", f"应以 clarify 收尾，实际={names}"
    assert events[-1]["question"], "clarify 必须给出澄清问题"

    # 不得进入 research / generate（信息不足就不该烧昂贵生成）
    phases = [e.get("phase") for e in events if e["event"] == "phase"]
    assert "research" not in phases
    assert "generate" not in phases


async def test_ut02_rejects_empty_and_whitespace_input(classify_not_ready):
    for vague in ("", "   ", "测试"):
        events = [e async for e in suite_agent.run_generation_events(None, vague)]
        assert events[-1]["event"] == "clarify", f"输入 {vague!r} 应澄清"
