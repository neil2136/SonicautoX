"""L1 单元 · UT-10：SSE 心跳事件契约（automation.py:4280-4295）

现状说明：心跳间隔在 send_message_v2 的闭包内硬编码为 `_aio.sleep(15)`，
且 `_stream()` 是端点闭包、无法单独实例化，因此 L1 只能做“契约存在性”断言。
真正的间隔行为验证放在 L2（注入短时钟），见 auto_chat_exec_plan.md §3。
"""
from __future__ import annotations

import inspect

import pytest

from app.api.v1.endpoints import automation


@pytest.fixture(scope="module")
def sse_source() -> str:
    return inspect.getsource(automation)


def test_ut10_heartbeat_comment_format(sse_source):
    """心跳必须是 SSE 注释帧 `: ping\\n\\n`，否则前端/代理识别不了。"""
    assert '": ping\\n\\n"' in sse_source


def test_ut10_heartbeat_interval_is_15s(sse_source):
    assert "sleep(15)" in sse_source, "心跳间隔应为 15s（硬编码，需提为可配置常量）"


def test_ut10_stream_terminates_with_done_sentinel(sse_source):
    """流必须以 `data: [DONE]` 收尾，前端据此关闭连接。"""
    assert 'data: [DONE]\\n\\n' in sse_source


def test_ut10_v2_endpoint_route_exists():
    routes = [r.path for r in automation.router.routes]
    assert "/automation/conversations/{conv_id}/messages/v2" in routes
