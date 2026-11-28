"""L5 对抗 · AD-09：研究阶段工具调用轰炸（预算截断）。

场景：诱导 RESEARCH 反复调用同一工具。
设计契约（suite_agent.py:62-66，RESEARCH_PROMPT）是“总共不超过 MAX_RESEARCH_STEPS 次”，
但该上限目前**只写在 Prompt 里**，循环没有任何代码级计数/截断 —— 见缺陷 G1。
因此 `_bounded` 用例以 xfail(strict) 钉住：修复后它会 xpass 并提醒移除标记。
"""
from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage

from app.core import suite_agent
from app.core.suite_schemas import ResearchBrief
from tests.conftest import make_suite_output

BURST = 20  # 远超 6 次预算的轰炸量


@pytest.fixture
def tool_call_storm(monkeypatch):
    """用假 Agent 制造连续 BURST 次工具调用，隔离 LangGraph 与真实工具。"""
    class _FakeResearchAgent:
        def astream(self, messages, stream_mode=None):
            return self._gen()

        async def _gen(self):
            for i in range(BURST):
                yield {"agent": {"messages": [AIMessage(
                    content="",
                    tool_calls=[{"name": "search_endpoints",
                                 "args": {"module": "interfaces"}, "id": f"call_{i}"}],
                )]}}
            yield {"agent": {"messages": [AIMessage(content="研究简报：已收集真实端点。")]}}

    monkeypatch.setattr(suite_agent, "get_llm", lambda **kw: object())
    monkeypatch.setattr(suite_agent, "build_tools", lambda: [])
    monkeypatch.setattr(suite_agent, "create_agent",
                        lambda llm, tools, system_prompt=None: _FakeResearchAgent())

    async def fake_structured(llm, schema, messages, timeout=180):
        if schema is ResearchBrief:
            return ResearchBrief(test_type="api", module="interfaces", ready_to_generate=True)
        return make_suite_output()

    monkeypatch.setattr(suite_agent, "ainvoke_structured", fake_structured)
    return BURST


async def test_ad09_storm_does_not_hang_or_crash(tool_call_storm):
    """轰炸下链路仍必须收敛并收尾（鲁棒性，独立于缺陷是否修复）。"""
    events = [e async for e in suite_agent.run_generation_events(None, "配置 X3 为 LAN zone")]

    tool_calls = [e for e in events if e["event"] == "tool_call"]
    assert tool_calls, "假 Agent 的调用应被记录为 tool_call 事件"
    assert all("name" in e and "args" in e for e in tool_calls), "tool_call 事件契约"
    assert events[-1]["event"] in ("done", "error"), "链路必须收敛，不得挂起"


async def test_ad09_research_tool_calls_bounded_by_max_steps(tool_call_storm):
    """G1 已修：20 次轰炸必须被硬截断到 MAX_RESEARCH_STEPS。"""
    events = [e async for e in suite_agent.run_generation_events(None, "配置 X3 为 LAN zone")]
    done = next(e for e in events if e["event"] == "done")
    trace = done.get("tool_trace") or []

    assert len(trace) <= suite_agent.MAX_RESEARCH_STEPS, (
        f"研究工具调用 {len(trace)} 次，超出预算 {suite_agent.MAX_RESEARCH_STEPS}"
    )
    # 截断必须给 warning（可观测性），且链路仍收敛到 done
    warnings = [e for e in events if e["event"] == "warning" and e.get("stage") == "research"]
    assert warnings, "硬截断必须产出 research warning 事件"
