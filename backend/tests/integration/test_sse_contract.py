"""L2 集成 · IT-01 / IT-02 / IT-03：SSE /messages/v2 契约（ASGI 全链路 + 真实 PG）

策略：
- httpx ASGITransport 直驱 FastAPI app；get_db 用真实 PG session；get_current_user
  override 为 dev 库真实用户（满足 GeneratedSuite.user_id FK）。
- run_generation_events 在 _stream() 内运行时 import → patch 模块属性即可注入假事件源；
  create_suite 保留真实实现（顺带覆盖 IT-12 的 draft 落库断言）。
- IT-03 心跳：`_aio.sleep(15)` 硬编码无法真等，patch asyncio.sleep 为
  "前几次长 sleep 加速、之后拉长"的版本，业务事件间用真实短 sleep 制造窗口。
- 所有 DB 数据用后清理。
"""
from __future__ import annotations

import asyncio
import json
import types

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.main import app
from app.api.v1.deps import get_current_user
from app.core.database import get_db
from app.models.automation import Conversation, GeneratedSuite, GeneratedSuiteVersion, Message


# ── DB 数据创建/清理 ─────────────────────────────────────────────────────
@pytest.fixture
async def ctx(db_session_factory):
    """创建测试会话 + 选定真实用户；结束后清理消息/会话/套件。"""
    async with db_session_factory() as db:
        from app.models.user import User
        uid = (await db.execute(select(User.id).limit(1))).scalar_one_or_none()
        if uid is None:
            pytest.skip("dev 库无用户")
        conv = Conversation(title="it_sse_contract", user_id=uid)
        db.add(conv)
        await db.commit()
        await db.refresh(conv)
        yield {"uid": uid, "conv_id": conv.id}
        # cleanup
        suite_ids = (await db.execute(select(GeneratedSuite.id).where(
            GeneratedSuite.conversation_id == conv.id))).scalars().all()
        for sid in suite_ids:
            await db.execute(delete(GeneratedSuiteVersion).where(
                GeneratedSuiteVersion.suite_id == sid))
        await db.execute(delete(GeneratedSuite).where(
            GeneratedSuite.conversation_id == conv.id))
        await db.execute(delete(Message).where(Message.conversation_id == conv.id))
        await db.execute(delete(Conversation).where(Conversation.id == conv.id))
        await db.commit()


@pytest.fixture
async def client(ctx, db_session_factory):
    app.dependency_overrides[get_current_user] = lambda: types.SimpleNamespace(
        id=ctx["uid"], username="it_user")
    async def _db():
        async with db_session_factory() as s:
            yield s
    app.dependency_overrides[get_db] = _db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        yield c
    app.dependency_overrides.clear()


async def _collect_sse(client, conv_id, content="配置 X3 为 LAN zone") -> tuple[list[dict], int]:
    """返回 (业务事件列表, ping 数)。data: [DONE] 不计入。"""
    events, pings = [], 0
    async with client.stream(
        "POST", f"/api/v1/automation/conversations/{conv_id}/messages/v2",
        json={"content": content},
    ) as resp:
        assert resp.status_code == 200, await resp.aread()
        async for line in resp.aiter_lines():
            if line.startswith(": ping"):
                pings += 1
            elif line.startswith("data:"):
                payload = line[5:].strip()
                if payload == "[DONE]":
                    break
                events.append(json.loads(payload))
    return events, pings


def _fake_events_script(*, slow: bool = False, boom: bool = False):
    """构造假 run_generation_events：依次产出标准五阶段事件。"""
    async def fake(db, requirement, history, hint):
        async def maybe_pause():
            if slow:
                await asyncio.sleep(0.4)  # < 5s，走真实 sleep，给心跳留窗口
        await maybe_pause()
        yield {"event": "phase", "phase": "classify"}
        yield {"event": "classified", "test_type": "api", "module": "interfaces", "ready": True}
        await maybe_pause()
        yield {"event": "phase", "phase": "research"}
        yield {"event": "tool_call", "name": "search_endpoints", "args": {"module": "interfaces"}}
        await maybe_pause()
        yield {"event": "phase", "phase": "generate"}
        if boom:
            raise RuntimeError("generate exploded")
        yield {"event": "phase", "phase": "validate"}
        yield {"event": "validation", "valid": True, "errors": []}
        from tests.conftest import make_suite_files
        yield {
            "event": "done", "summary": "配置 X3 为 LAN zone 的接口套件",
            "test_type": "api", "module": "interfaces",
            "files": make_suite_files(),
            "manifest": {"module": "interfaces", "framework": True,
                         "test_file": "test_interfaces_generated.py"},
            "valid": True, "framework_commit": "abc123", "tool_trace": [],
        }
    return fake


@pytest.fixture
def patch_agent(monkeypatch):
    def _apply(**kw):
        monkeypatch.setattr("app.core.suite_agent.run_generation_events",
                            _fake_events_script(**kw))
    return _apply


# ── IT-01 事件顺序 + done 落库 draft（含 IT-12 的 ASGI 侧断言） ────────────
async def test_it01_sse_event_order_and_done_persists_draft(
        client, ctx, patch_agent, db_session_factory):
    patch_agent()
    events, _ = await _collect_sse(client, ctx["conv_id"])

    kinds = [e["event"] for e in events]
    assert kinds[0] == "phase" and events[0]["phase"] == "classify"
    assert kinds.index("classified") < kinds.index("tool_call"), "分类必须在工具调用前"
    phases = [e.get("phase") for e in events if e["event"] == "phase"]
    assert phases == ["classify", "research", "generate", "validate"], phases

    done = events[-1]
    assert done["event"] == "done"
    assert done["suite_id"], "done 必须携带落库后的 suite_id"
    assert done["status"] == "draft", "生成套件必须以 draft 落库（IT-12）"
    assert done["files"] and done["manifest"]["module"] == "interfaces"

    # 助手消息也已持久化（含 suite meta）
    async with db_session_factory() as db:
        msgs = (await db.execute(select(Message).where(
            Message.conversation_id == ctx["conv_id"]))).scalars().all()
    roles = [m.role for m in msgs]
    assert "user" in roles and "assistant" in roles


# ── IT-02 生成流内部异常 → error 事件 + 正常收尾（不挂起、不 500） ──────────
async def test_it02_stream_exception_yields_error_event_and_closes(
        client, ctx, patch_agent, db_session_factory):
    patch_agent(boom=True)
    events, _ = await _collect_sse(client, ctx["conv_id"])

    errors = [e for e in events if e["event"] == "error"]
    assert errors, f"必须产出 error 事件：{[e['event'] for e in events]}"
    assert errors[0]["stage"] == "stream"
    assert "generate exploded" in errors[0]["message"]
    assert events[-1]["event"] == "error", "error 之后不得再有业务事件"
    # 无 done → 不得创建套件
    async with db_session_factory() as db:
        n = (await db.execute(select(GeneratedSuite).where(
            GeneratedSuite.conversation_id == ctx["conv_id"]))).scalars().all()
    assert n == []


# ── IT-03 慢速生成时心跳帧穿插 + [DONE] 收尾 ──────────────────────────────
async def test_it03_heartbeat_interleaves_during_slow_generation(
        client, ctx, patch_agent, monkeypatch):
    patch_agent(slow=True)

    real_sleep = asyncio.sleep
    calls = {"n": 0}

    async def fast_sleep(delay):
        if delay >= 5:  # 心跳的 15s：前三次加速产生 ping，之后拉长避免刷屏
            calls["n"] += 1
            await real_sleep(0.05 if calls["n"] <= 3 else 60)
        else:
            await real_sleep(delay)

    monkeypatch.setattr(asyncio, "sleep", fast_sleep)

    events, pings = await _collect_sse(client, ctx["conv_id"])
    assert pings >= 1, "慢速生成期间必须有心跳帧"
    assert events[-1]["event"] == "done", "心跳不得破坏业务流收尾"
