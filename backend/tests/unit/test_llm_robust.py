"""L1 单元 · UT-09：ainvoke_structured 的 None 守卫与降级（llm.py:122）

核心不变量：模型只吐 reasoning、SDK 静默返回 None 时，
**绝不静默返回 None**，必须抛错后走 plain-completion 降级路。
"""
from __future__ import annotations

import json

import pytest

from app.core.llm import ainvoke_structured
from tests.fakes.llm import FakeLLM


class _Result:
    """被解析出的“结构化结果”占位（只需可比较）。"""

    def __init__(self, data):
        self.data = data

    def __eq__(self, other):
        return isinstance(other, _Result) and other.data == self.data


class DemoSchema:
    """pydantic 风格的最小 schema：提供 __name__ 与 model_validate。"""

    @classmethod
    def model_validate(cls, d):
        return _Result(d)


MESSAGES = [{"role": "user", "content": "生成接口测试"}]


# ── 正常路：function_calling 直接命中，不走降级 ──────────────────────────
async def test_ut09_function_calling_happy_path():
    llm = FakeLLM(structured=[_Result({"ok": True})], plain=[])
    out = await ainvoke_structured(llm, DemoSchema, MESSAGES)
    assert out == _Result({"ok": True})
    assert not any(c["kind"] == "plain" for c in llm.calls), "不应触发降级路"


# ── UT-09 主体：返回 None → 不静默，走降级并成功 ─────────────────────────
async def test_ut09_none_result_triggers_fallback(caplog):
    fenced = "```json\n" + json.dumps({"ok": True}) + "\n```"
    llm = FakeLLM(structured=[None], plain=[fenced])  # None 模拟静默空结果

    with caplog.at_level("WARNING"):
        out = await ainvoke_structured(llm, DemoSchema, MESSAGES)

    assert out == _Result({"ok": True}), "None 后应降级成功，而不是返回 None"
    assert any("fallback" in r.message for r in caplog.records), "应记录降级日志"


# ── 两路全失败：异常向上抛（不允许返回 None） ────────────────────────────
async def test_ut09_both_paths_fail_raises():
    llm = FakeLLM(structured=[None], plain=["not-a-json"])
    with pytest.raises(Exception) as ei:
        await ainvoke_structured(llm, DemoSchema, MESSAGES)
    assert not isinstance(ei.value, AssertionError)
    assert type(ei.value).__name__ != "NoneType"


# ── function_calling 抛异常（如 socket hang）也走降级 ────────────────────
async def test_ut09_function_calling_exception_falls_back():
    llm = FakeLLM(structured=[TimeoutError("socket hang")], plain=['{"ok": true}'])
    out = await ainvoke_structured(llm, DemoSchema, MESSAGES)
    assert out == _Result({"ok": True})


# ── 超时：整体被 asyncio.wait_for 兜住，不永久挂起 ───────────────────────
async def test_ut09_overall_timeout_cuts_off():
    import asyncio

    class _Hanging:
        async def ainvoke(self, messages):
            await asyncio.sleep(5)

    class _HangingLLM:
        def with_structured_output(self, schema, method=None, **kw):
            return _Hanging()

        async def ainvoke(self, messages):
            await asyncio.sleep(5)

    with pytest.raises(asyncio.TimeoutError):
        await ainvoke_structured(_HangingLLM(), DemoSchema, MESSAGES, timeout=0.1)


# ── UT-13：cli-hard 类 ValidationError retry 成功（缺 summary → 补全） ──
async def test_ut13_validation_error_retry_succeeds():
    """首次 plain 输出缺 summary/test_type/files/manifest 4 字段，
    ValidationError 触发后 retry，第二次补全成功。"""
    from app.core.suite_schemas import AgentSuiteOutput

    partial_json = '{"module": "dhcp"}'  # 故意只给 manifest.module，漏 4 字段
    complete_json = json.dumps({
        "summary": "DHCP 接口测试套件",
        "test_type": "api",
        "module": "dhcp",
        "files": [
            {"name": "tests/api/dhcp/cases.yaml", "language": "yaml", "content": "ai_x:\n  id: ai_x\n  steps: []\n  result: ok\n  marks: [smoke]\n  method: GET\n  endpoint: /sonicos/dhcp-server/ipv4\n  expected_status: 200"},
            {"name": "tests/api/dhcp/test_x.py", "language": "python", "content": "import pytest"},
            {"name": "manifest.json", "language": "json", "content": '{"module":"dhcp","framework":true,"test_file":"tests/api/dhcp/test_x.py"}'},
        ],
        "manifest": {"module": "dhcp", "framework": True,
                     "test_file": "tests/api/dhcp/test_x.py", "yaml_file": "tests/api/dhcp/cases.yaml"},
    })
    # fc 每次都走 None 守卫（结构剧本每次返回 None → ValueError），
    # 但 ValidationError retry 是 fc→plain 这条链的整体重跑，所以第二次也会
    # 再打一次 fc→plain。plain 剧本消耗顺序: partial → complete。
    llm = FakeLLM(structured=[None, None], plain=[partial_json, complete_json])

    out = await ainvoke_structured(llm, AgentSuiteOutput, MESSAGES)

    assert out.summary == "DHCP 接口测试套件"
    assert len(out.files) == 3
    # plain 剧本被完整消费 2 次（两次 fc→plain 各消耗一条）
    plain_calls = [c for c in llm.calls if c["kind"] == "plain"]
    assert len(plain_calls) == 2


# ── UT-13b：两次都 ValidationError → re-raise，不吞异常 ──────────────────
async def test_ut13b_validation_error_retry_exhausted_raises():
    from app.core.suite_schemas import AgentSuiteOutput

    llm = FakeLLM(
        structured=[None, None],
        plain=['{"module":"dhcp"}', '{"module":"dhcp"}'],  # 两次都缺字段
    )
    with pytest.raises(Exception) as ei:
        await ainvoke_structured(llm, AgentSuiteOutput, MESSAGES)
    assert "summary" in str(ei.value) or "ValidationError" in type(ei.value).__name__
    # 两次 retry 都消耗了 plain
    plain_calls = [c for c in llm.calls if c["kind"] == "plain"]
    assert len(plain_calls) == 2


# ── UT-13c：fc path 直接抛 ValidationError → 走 plain 成功，不触发 retry ───
async def test_ut13c_fc_validation_error_then_plain_succeeds():
    """fc path 的 model_validate 抛 ValidationError，我们 catch 后走 plain，
    plain 成功则整条 attempt 返回非 ValidationError → loop 正常返回，不 retry。"""
    from pydantic import ValidationError as PydanticVE
    from app.core.suite_schemas import AgentSuiteOutput

    try:
        AgentSuiteOutput.model_validate({})
    except PydanticVE as ve:
        real_ve = ve
    complete_json = json.dumps({
        "summary": "cli 测试套件", "test_type": "cli", "module": "cli",
        "files": [{"name": "tests/cli/test_x.py", "language": "python", "content": "x=1"},
                  {"name": "manifest.json", "language": "json",
                   "content": '{"module":"cli","framework":true,"test_file":"tests/cli/test_x.py"}'}],
        "manifest": {"module": "cli", "framework": True,
                     "test_file": "tests/cli/test_x.py"},
    })
    llm = FakeLLM(structured=[real_ve], plain=[complete_json])

    out = await ainvoke_structured(llm, AgentSuiteOutput, MESSAGES)

    assert out.test_type == "cli"
    # 只有一次 attempt：fc 失败 + plain 成功 → 非 ValidationError → 不 retry
    fc_calls = [c for c in llm.calls if c["kind"] == "structured"]
    plain_calls = [c for c in llm.calls if c["kind"] == "plain"]
    assert len(fc_calls) == 1
    assert len(plain_calls) == 1
