"""FakeLLM —— 按“剧本队列”返回，让用例完全确定、可重跑。

用途：UT-09（ainvoke_structured 的 None 守卫 / 降级）、UT-02（classify clarify）、
      L2 的 SSE 契约用例。

设计：不模拟 ChatOpenAI 的全部行为，只实现被测代码实际调用的两个入口：
      with_structured_output(schema, method).ainvoke(messages)
      ainvoke(messages)  → 返回带 .content 的对象
"""
from __future__ import annotations


class FakeRawMessage:
    """模拟 plain completion 的返回对象（只需 .content）。"""

    def __init__(self, content: str):
        self.content = content


class _FakeStructuredCaller:
    def __init__(self, script: list):
        self._script = script

    async def ainvoke(self, messages):
        if not self._script:
            raise AssertionError("FakeLLM structured 剧本已耗尽（用例预期外多调用了一次）")
        nxt = self._script.pop(0)
        if isinstance(nxt, BaseException):
            raise nxt
        return nxt


class FakeLLM:
    """可编排的假 LLM。

    Args:
        structured: function_calling 路径的返回剧本，元素为
                    对象 / 异常实例（抛异常）/ None（模拟静默 None）
        plain:      plain completion 路径的 .content 字符串剧本
    """

    def __init__(self, structured: list | None = None, plain: list[str] | None = None):
        self._structured = list(structured or [])
        self._plain = list(plain or [])
        self.calls: list[dict] = []

    def with_structured_output(self, schema, method=None, **kwargs):
        self.calls.append({"kind": "structured", "schema": getattr(schema, "__name__", schema),
                           "method": method})
        return _FakeStructuredCaller(self._structured)

    async def ainvoke(self, messages):
        self.calls.append({"kind": "plain"})
        content = self._plain.pop(0) if self._plain else ""
        return FakeRawMessage(content)
