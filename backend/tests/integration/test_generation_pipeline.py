"""L2 集成 · IT-04 ~ IT-09 / IT-11：生成链路（CLASSIFY→RESEARCH→GENERATE→VALIDATE→DONE）

直接驱动真实 run_generation_events，用 FakeAgent + 剧本化 ainvoke_structured 注入
确定性数据。run_generation_events 内部不使用 db 参数（工具自开 session），传 None。
"""
from __future__ import annotations

import pytest
import yaml
from langchain_core.messages import AIMessage, ToolMessage

from app.core import suite_agent
from app.core.suite_schemas import ResearchBrief
from tests.conftest import make_suite_files, make_suite_output


# ── 假研究 Agent：按剧本产出 updates chunk ──────────────────────────────
class FakeResearchAgent:
    """steps 为消息列表，每条包成一个 {node: {messages:[msg]}} chunk。"""

    def __init__(self, steps: list):
        self._steps = steps

    def astream(self, input, stream_mode=None):
        return self._gen()

    async def _gen(self):
        for msg in self._steps:
            yield {"agent": {"messages": [msg]}}


def _tool_call_msg(name: str, args: dict, call_id: str = "c1") -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])


NORMAL_RESEARCH_STEPS = [
    _tool_call_msg("search_endpoints", {"module": "interfaces"}),
    ToolMessage(content="Found 3 endpoints: PUT /sonicos/interfaces/ipv4/name/X3 ...",
                name="search_endpoints", tool_call_id="c1"),
    AIMessage(content="研究简报：已拿到真实端点与框架写法。"),
]


# ── 链路 patch：get_llm / create_agent / ainvoke_structured / fw source ──
@pytest.fixture
def pipeline(monkeypatch):
    """返回 (captured, set_script) —— captured 记录每次结构化调用的 schema+messages。"""
    captured: list[dict] = []
    script: list = []

    monkeypatch.setattr(suite_agent, "get_llm", lambda **kw: object())
    monkeypatch.setattr(suite_agent, "build_tools", lambda: [])
    monkeypatch.setattr(suite_agent, "create_agent",
                        lambda llm, tools, system_prompt=None: FakeResearchAgent(NORMAL_RESEARCH_STEPS))

    class _FakeSnap:
        commit = "abc123"

    class _FakeSource:
        def checkout(self):
            return _FakeSnap()

    monkeypatch.setattr(suite_agent, "get_default_source", lambda: _FakeSource())

    async def fake_structured(llm, schema, messages, timeout=180):
        captured.append({"schema": schema, "messages": messages})
        nxt = script.pop(0)
        if isinstance(nxt, BaseException):
            raise nxt
        return nxt

    monkeypatch.setattr(suite_agent, "ainvoke_structured", fake_structured)

    def set_agent_steps(steps):
        monkeypatch.setattr(suite_agent, "create_agent",
                            lambda llm, tools, system_prompt=None: FakeResearchAgent(steps))

    ready_brief = ResearchBrief(test_type="api", module="interfaces", ready_to_generate=True)
    return captured, script, ready_brief, set_agent_steps


async def _run() -> list[dict]:
    return [e async for e in suite_agent.run_generation_events(None, "配置 X3 为 LAN zone")]


def _bad_suite_output():
    """首版生成缺必填字段（marks 等），validate 必失败。"""
    files = make_suite_files()
    files[0]["content"] = yaml.safe_dump(
        {"TC-01": {"id": "TC-01", "method": "GET", "endpoint": "/x"}}, allow_unicode=True)
    from app.core.suite_schemas import AgentSuiteOutput
    data = make_suite_output().model_dump()
    data["files"] = files
    return AgentSuiteOutput.model_validate(data)


# ── IT-04 tool_trace 记录研究工具调用 ─────────────────────────────────────
async def test_it04_tool_trace_records_search_endpoints(pipeline):
    captured, script, brief, _ = pipeline
    script.extend([brief, make_suite_output()])

    events = await _run()
    done = next(e for e in events if e["event"] == "done")

    trace = done["tool_trace"]
    assert any(t["tool"] == "search_endpoints" for t in trace), trace
    assert all("tool" in t and "args" in t for t in trace), "trace 契约 {tool, args}"
    # tool_call SSE 事件与 trace 一一对应
    sse_tool_calls = [e for e in events if e["event"] == "tool_call"]
    assert len(sse_tool_calls) == len(trace)
    assert all("name" in e and "args" in e for e in sse_tool_calls)


# ── IT-05 研究步数 ≤ MAX_RESEARCH_STEPS（G1 已修：代码级硬截断） ─────────
async def test_it05_tool_trace_bounded_by_max_steps(pipeline):
    captured, script, brief, _ = pipeline
    steps = [_tool_call_msg("search_endpoints", {"module": f"m{i}"}, f"c{i}") for i in range(15)]
    steps.append(AIMessage(content="简报"))
    pipeline[3](steps)  # set_agent_steps
    script.extend([brief, make_suite_output()])

    events = await _run()
    done = next(e for e in events if e["event"] == "done")
    assert len(done["tool_trace"]) <= suite_agent.MAX_RESEARCH_STEPS


# ── IT-06 RAG 检索纪律：Prompt 静态契约 + 不同 query 正常记录 ─────────────
def test_it06_prompt_caps_rag_at_2_distinct_queries():
    prompt = suite_agent.RESEARCH_PROMPT
    assert "search_framework_knowledge 最多调用 2 次" in prompt
    assert "query 必须明显不同" in prompt


async def test_it06_distinct_rag_queries_recorded_in_order(pipeline):
    captured, script, brief, _ = pipeline
    steps = [
        _tool_call_msg("search_framework_knowledge", {"query": "CRUDBaseTest helper 写法"}, "r1"),
        ToolMessage(content="helper 用法 ...", name="search_framework_knowledge", tool_call_id="r1"),
        _tool_call_msg("search_framework_knowledge", {"query": "YAML 用例样例 interfaces"}, "r2"),
        ToolMessage(content="样例 ...", name="search_framework_knowledge", tool_call_id="r2"),
        AIMessage(content="简报"),
    ]
    pipeline[3](steps)
    script.extend([brief, make_suite_output()])

    events = await _run()
    done = next(e for e in events if e["event"] == "done")
    rag_calls = [t for t in done["tool_trace"] if t["tool"] == "search_framework_knowledge"]

    assert len(rag_calls) == 2
    assert rag_calls[0]["args"]["query"] != rag_calls[1]["args"]["query"]


async def test_it06_g6_rag_third_call_blocked_and_truncated(pipeline):
    """G6：第 3 次 RAG 调用不计入 trace，研究阶段截断并给 warning。"""
    captured, script, brief, _ = pipeline
    steps = [
        _tool_call_msg("search_endpoints", {"module": "interfaces"}, "e1"),
        ToolMessage(content="endpoints ...", name="search_endpoints", tool_call_id="e1"),
        _tool_call_msg("search_framework_knowledge", {"query": "q1"}, "r1"),
        ToolMessage(content="c1", name="search_framework_knowledge", tool_call_id="r1"),
        _tool_call_msg("search_framework_knowledge", {"query": "q2"}, "r2"),
        ToolMessage(content="c2", name="search_framework_knowledge", tool_call_id="r2"),
        _tool_call_msg("search_framework_knowledge", {"query": "q3-overflow"}, "r3"),
        ToolMessage(content="c3", name="search_framework_knowledge", tool_call_id="r3"),
        AIMessage(content="简报"),
    ]
    pipeline[3](steps)
    script.extend([brief, make_suite_output()])

    events = await _run()
    done = next(e for e in events if e["event"] == "done")
    rag = [t for t in done["tool_trace"] if t["tool"] == "search_framework_knowledge"]

    assert len(rag) == suite_agent.RAG_MAX_CALLS == 2, f"超限调用必须被拦截：{rag}"
    assert all(t["args"]["query"] != "q3-overflow" for t in rag)
    warnings = [e for e in events if e["event"] == "warning" and e.get("stage") == "research"]
    assert any("search_framework_knowledge" in w["message"] for w in warnings)


# ── IT-07 done 事件载荷通过 schema 契约 ───────────────────────────────────
async def test_it07_done_payload_matches_schema(pipeline):
    captured, script, brief, _ = pipeline
    script.extend([brief, make_suite_output()])

    events = await _run()
    done = next(e for e in events if e["event"] == "done")

    assert done["test_type"] in ("api", "cli", "ui", "functional")
    assert done["module"] == "interfaces"
    assert isinstance(done["files"], list) and done["files"]
    for f in done["files"]:
        assert {"name", "language", "content"} <= set(f), f
    assert {"module", "test_file"} <= set(done["manifest"])
    assert done["valid"] is True
    assert done["framework_commit"] == "abc123"


# ── IT-08 首次校验失败 → 触发 repair 并收敛 ──────────────────────────────
async def test_it08_validation_failure_triggers_repair(pipeline):
    captured, script, brief, _ = pipeline
    script.extend([brief, _bad_suite_output(), make_suite_output()])  # 坏→修复好

    events = await _run()
    names = [e["event"] for e in events]
    validations = [e for e in events if e["event"] == "validation"]

    assert validations[0]["valid"] is False, "首版必须校验失败"
    assert "phase" in names
    phases = [e.get("phase") for e in events if e["event"] == "phase"]
    assert "repair" in phases, f"应进入 repair 阶段：{phases}"
    assert validations[-1].get("repaired") is True
    assert validations[-1]["valid"] is True
    assert events[-1]["event"] == "done" and events[-1]["valid"] is True


async def test_it08b_repair_input_contains_real_endpoint_list(pipeline):
    """G7：端点类错误的 repair 输入必须注入真实端点清单（选择题，非再猜一次）。"""
    captured, script, brief, _ = pipeline
    script.extend([brief, _bad_suite_output(), make_suite_output()])

    await _run()

    gen_calls = [c for c in captured if c["schema"].__name__ == "AgentSuiteOutput"]
    assert len(gen_calls) == 2, "generate + repair 共两次结构化调用"
    repair_text = "".join(str(m.content) for m in gen_calls[-1]["messages"]
                          if hasattr(m, "content"))
    assert "真实端点清单" in repair_text, "端点错误必须附带库中真实清单"
    assert "/api/sonicos/interfaces" in repair_text, "清单须含该模块真实端点"


# ── IT-09 repair 失败 → 保留首版 + warning，不崩溃 ────────────────────────
async def test_it09_repair_failure_keeps_first_version_with_warning(pipeline):
    captured, script, brief, _ = pipeline
    script.extend([brief, _bad_suite_output(), RuntimeError("repair llm timeout")])

    events = await _run()

    warnings = [e for e in events if e["event"] == "warning"]
    assert any(w.get("stage") == "repair" for w in warnings), "repair 失败必须给 warning"
    done = events[-1]
    assert done["event"] == "done"
    assert done["files"], "首版文件必须保留，不得为 None"
    assert done["valid"] is False, "首版校验失败状态必须如实透出"


# ── IT-11 load_generation_rules 结果注入 generate 输入 ────────────────────
async def test_it11_rules_tool_output_flows_into_generate_prompt(pipeline):
    captured, script, brief, _ = pipeline
    steps = [
        _tool_call_msg("load_generation_rules", {"test_module": "api"}, "g1"),
        ToolMessage(content="### 规则：payload 必须包资源键\nPOST zones 用 {\"zones\": [...]}",
                    name="load_generation_rules", tool_call_id="g1"),
        AIMessage(content="简报"),
    ]
    pipeline[3](steps)
    script.extend([brief, make_suite_output()])

    await _run()

    gen_calls = [c for c in captured if c["schema"].__name__ == "AgentSuiteOutput"]
    assert gen_calls, "generate 阶段必须发生结构化调用"
    gen_text = "".join(str(m.content) for m in gen_calls[0]["messages"])
    assert "规则：payload 必须包资源键" in gen_text, "规则工具结果必须进入 generate 输入"
    assert "工具检索到的真实数据" in gen_text
