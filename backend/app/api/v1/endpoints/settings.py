"""Phase 8 — Settings module: app settings, AI API key, integrations, logs, notes."""
import uuid
import asyncio
from datetime import datetime, timezone
from typing import Optional, Any, AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.api.v1.deps import get_current_user
from app.models.user import User
from app.models.harbor import SystemSetting
from app.models.phase8 import Note, AuditLog

router = APIRouter()


# ── helpers ──────────────────────────────────────────────────────────────────

async def _get_setting(db: AsyncSession, key: str) -> dict:
    r = await db.execute(select(SystemSetting).where(SystemSetting.key == key))
    s = r.scalar_one_or_none()
    return s.value if s else {}


async def _set_setting(db: AsyncSession, key: str, value: dict) -> None:
    r = await db.execute(select(SystemSetting).where(SystemSetting.key == key))
    s = r.scalar_one_or_none()
    if s:
        s.value = value
    else:
        db.add(SystemSetting(key=key, value=value))
    await db.commit()


# ── ALL / CURRENT ─────────────────────────────────────────────────────────────

@router.get("/settings/all")
async def get_all_settings(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    r = await db.execute(select(SystemSetting))
    settings = r.scalars().all()
    return {s.key: s.value for s in settings}


@router.get("/settings/current")
async def get_current_settings(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    app = await _get_setting(db, "app")
    return {
        "platform_name": app.get("platform_name", "SonicAutoX"),
        "version": "1.0.0",
        "debug_mode": app.get("debug_mode", False),
        "user": {"id": current_user.id, "username": current_user.username, "is_superuser": current_user.is_superuser},
    }


# ── APP ───────────────────────────────────────────────────────────────────────

@router.get("/settings/app")
async def get_app_settings(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = await _get_setting(db, "app")
    return {
        "platform_name": data.get("platform_name", "SonicAutoX"),
        "debug_mode": data.get("debug_mode", False),
        "default_timezone": data.get("default_timezone", "UTC"),
        "session_timeout_minutes": data.get("session_timeout_minutes", 480),
        "max_concurrent_executions": data.get("max_concurrent_executions", 10),
    }


@router.put("/settings/app")
async def update_app_settings(
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    current = await _get_setting(db, "app")
    current.update(body)
    await _set_setting(db, "app", current)
    return current


# ── AI API KEY ────────────────────────────────────────────────────────────────

@router.get("/settings/ai-api")
async def get_ai_settings(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = await _get_setting(db, "ai_api")
    # Mask key
    key = data.get("api_key", "")
    masked = key[:8] + "..." + key[-4:] if len(key) > 12 else ("*" * len(key) if key else "")
    return {
        "provider": data.get("provider", "zhipuai"),
        "model": data.get("model", "glm-4-flash"),
        "api_key_masked": masked,
        "has_key": bool(key),
        "base_url": data.get("base_url", ""),
    }


@router.put("/settings/ai-api")
async def update_ai_settings(
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    import os
    current = await _get_setting(db, "ai_api")
    current.update(body)
    await _set_setting(db, "ai_api", current)
    # Sync all AI env vars so ai_client.py picks them up immediately (lazy reads env)
    if "api_key" in body:
        os.environ["GLM_API_KEY"] = body["api_key"]
    if "model" in body:
        os.environ["GLM_MODEL"] = body["model"]
    if "provider" in body:
        os.environ["AI_PROVIDER"] = body["provider"]
    if "base_url" in body:
        os.environ["AI_BASE_URL"] = body["base_url"] or ""
    return {"ok": True, "provider": current.get("provider", "zhipuai")}


@router.post("/settings/test-ai")
async def test_ai_connection(
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Test AI connectivity using the supplied config (or fall back to saved env)."""
    import os
    from app.core import ai_client

    # Use values from request body if provided; fall back to current env/saved
    saved = await _get_setting(db, "ai_api")
    provider = body.get("provider") or os.getenv("AI_PROVIDER", saved.get("provider", "zhipuai"))
    api_key  = body.get("api_key")  or os.getenv("GLM_API_KEY", saved.get("api_key", ""))
    model    = body.get("model")    or os.getenv("GLM_MODEL",   saved.get("model", "glm-4-flash"))
    base_url = body.get("base_url", os.getenv("AI_BASE_URL", saved.get("base_url", "")))

    try:
        messages = [{"role": "user", "content": "reply with the single word: ok"}]
        if provider == "deepseek":
            result = await ai_client._chat_deepseek(api_key, base_url, model, messages, 16, None)
        else:
            result = await ai_client._chat_glm(api_key, model, messages, 16, None)
        return {"success": True, "message": f"连接成功，provider={provider}，响应: {result['content'][:80]}"}
    except Exception as e:
        return {"success": False, "message": str(e)}


# ── GITLAB ────────────────────────────────────────────────────────────────────

@router.get("/settings/gitlab")
async def get_gitlab_settings(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = await _get_setting(db, "gitlab")
    return {
        "gitlab_url": data.get("gitlab_url", ""),
        "token_masked": "***" if data.get("token") else "",
        "has_token": bool(data.get("token")),
        "default_namespace": data.get("default_namespace", ""),
    }


@router.put("/settings/gitlab")
async def update_gitlab_settings(
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    current = await _get_setting(db, "gitlab")
    current.update(body)
    await _set_setting(db, "gitlab", current)
    return {"ok": True}


@router.post("/settings/test-gitlab")
async def test_gitlab(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    import httpx
    data = await _get_setting(db, "gitlab")
    url = data.get("gitlab_url", "")
    token = data.get("token", "")
    if not url:
        return {"success": False, "message": "GitLab URL 未配置"}
    try:
        async with httpx.AsyncClient(timeout=10, verify=False) as c:
            resp = await c.get(f"{url}/api/v4/version", headers={"PRIVATE-TOKEN": token} if token else {})
            if resp.status_code == 200:
                return {"success": True, "message": "GitLab 连接成功", "version": resp.json().get("version")}
            return {"success": False, "message": f"HTTP {resp.status_code}"}
    except Exception as e:
        return {"success": False, "message": str(e)}


# ── RABBITMQ ──────────────────────────────────────────────────────────────────

@router.get("/settings/rabbitmq")
async def get_rabbitmq_settings(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = await _get_setting(db, "rabbitmq")
    return {
        "host": data.get("host", "rabbitmq"),
        "port": data.get("port", 5672),
        "vhost": data.get("vhost", "/"),
        "username": data.get("username", "guest"),
        "has_password": bool(data.get("password")),
    }


@router.put("/settings/rabbitmq")
async def update_rabbitmq_settings(
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    current = await _get_setting(db, "rabbitmq")
    current.update(body)
    await _set_setting(db, "rabbitmq", current)
    return {"ok": True}


@router.post("/settings/test-rabbitmq")
async def test_rabbitmq(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    import aio_pika
    import os
    data = await _get_setting(db, "rabbitmq")
    host = data.get("host", os.getenv("RABBITMQ_HOST", "rabbitmq"))
    port = data.get("port", 5672)
    user = data.get("username", "guest")
    pwd = data.get("password", "guest")
    try:
        conn = await asyncio.wait_for(
            aio_pika.connect_robust(f"amqp://{user}:{pwd}@{host}:{port}/"),
            timeout=5
        )
        await conn.close()
        return {"success": True, "message": f"RabbitMQ 连接成功 ({host}:{port})"}
    except Exception as e:
        return {"success": False, "message": str(e)}


# ── REDIS ─────────────────────────────────────────────────────────────────────

@router.get("/settings/redis")
async def get_redis_settings(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = await _get_setting(db, "redis")
    import os
    return {
        "host": data.get("host", os.getenv("REDIS_HOST", "redis")),
        "port": data.get("port", 6379),
        "db": data.get("db", 0),
        "has_password": bool(data.get("password")),
    }


@router.put("/settings/redis")
async def update_redis_settings(
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    current = await _get_setting(db, "redis")
    current.update(body)
    await _set_setting(db, "redis", current)
    return {"ok": True}


@router.post("/settings/test-redis")
async def test_redis(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    import os
    from app.core.redis_client import get_redis
    try:
        r = get_redis()
        await r.ping()
        return {"success": True, "message": "Redis 连接成功"}
    except Exception as e:
        return {"success": False, "message": str(e)}


# ── WORKFLOW ──────────────────────────────────────────────────────────────────

@router.get("/settings/workflow")
async def get_workflow_settings(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = await _get_setting(db, "workflow")
    return {
        "max_parallel_runs": data.get("max_parallel_runs", 5),
        "default_timeout_minutes": data.get("default_timeout_minutes", 30),
        "retry_on_failure": data.get("retry_on_failure", False),
        "notify_on_completion": data.get("notify_on_completion", False),
    }


@router.put("/settings/workflow")
async def update_workflow_settings(
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    current = await _get_setting(db, "workflow")
    current.update(body)
    await _set_setting(db, "workflow", current)
    return {"ok": True}


# ── NOTES ─────────────────────────────────────────────────────────────────────

@router.get("/settings/notes")
async def list_notes(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    r = await db.execute(
        select(Note).where(Note.user_id == current_user.id).order_by(Note.updated_at.desc().nullslast())
    )
    return r.scalars().all()


@router.post("/settings/notes")
async def create_note(
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    note = Note(
        title=body.get("title"),
        content=body.get("content"),
        category=body.get("category"),
        user_id=current_user.id,
    )
    db.add(note)
    await db.commit()
    await db.refresh(note)
    return note


@router.put("/settings/notes/{note_id}")
async def update_note(
    note_id: int,
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    note = await db.get(Note, note_id)
    if not note:
        raise HTTPException(404, "Note not found")
    for k, v in body.items():
        if hasattr(note, k):
            setattr(note, k, v)
    await db.commit()
    await db.refresh(note)
    return note


@router.delete("/settings/notes/{note_id}", status_code=204)
async def delete_note(
    note_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    note = await db.get(Note, note_id)
    if not note:
        raise HTTPException(404, "Note not found")
    await db.delete(note)
    await db.commit()


# ── LOGS ──────────────────────────────────────────────────────────────────────

@router.get("/settings/logs/containers")
async def get_container_logs(
    lines: int = 100,
    current_user: User = Depends(get_current_user),
):
    import subprocess
    try:
        result = subprocess.run(
            ["docker", "logs", "--tail", str(lines), "sonicautox-backend-1"],
            capture_output=True, text=True, timeout=10
        )
        return {"logs": result.stdout + result.stderr, "lines": lines}
    except Exception as e:
        return {"logs": f"Error: {e}", "lines": 0}


@router.get("/settings/logs/level")
async def get_log_level(current_user: User = Depends(get_current_user)):
    import logging
    return {"level": logging.getLevelName(logging.getLogger().level)}


@router.post("/settings/logs/level")
async def set_log_level(
    level: str = "INFO",
    current_user: User = Depends(get_current_user),
):
    import logging
    numeric = getattr(logging, level.upper(), logging.INFO)
    logging.getLogger().setLevel(numeric)
    return {"ok": True, "level": level.upper()}


@router.get("/settings/logs/stream/{source}")
async def stream_logs(
    source: str,
    current_user: User = Depends(get_current_user),
):
    async def _gen():
        for i in range(20):
            yield f"data: [{datetime.now(timezone.utc).isoformat()}] [{source}] Log line {i+1}\n\n"
            await asyncio.sleep(0.5)
    return StreamingResponse(_gen(), media_type="text/event-stream")


# ── REFRESH ───────────────────────────────────────────────────────────────────

@router.post("/settings/refresh")
async def refresh_settings(current_user: User = Depends(get_current_user)):
    return {"ok": True, "refreshed_at": datetime.now(timezone.utc).isoformat()}


# ── AUDIT LOGS ────────────────────────────────────────────────────────────────

@router.get("/audit-logs")
async def get_audit_logs(
    page: int = 1,
    page_size: int = 50,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.is_superuser:
        raise HTTPException(403, "Admin only")
    q = select(AuditLog).order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    r = await db.execute(q)
    return r.scalars().all()


# ── ADMIN TOKEN USAGE ─────────────────────────────────────────────────────────

@router.get("/admin/token-usage/summary")
async def token_usage_summary(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from sqlalchemy import func as sqlfunc
    from app.models.automation import Message
    r = await db.execute(select(sqlfunc.sum(Message.tokens_used)))
    total = r.scalar() or 0
    return {"total_tokens": total, "estimated_cost_usd": round(total * 0.000001, 4)}


@router.get("/admin/token-usage/by-user")
async def token_usage_by_user(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from sqlalchemy import func as sqlfunc
    from app.models.automation import Message, Conversation
    r = await db.execute(
        select(Conversation.user_id, sqlfunc.sum(Message.tokens_used).label("tokens"))
        .join(Message, Message.conversation_id == Conversation.id)
        .group_by(Conversation.user_id)
    )
    return [{"user_id": row[0], "tokens": row[1] or 0} for row in r.all()]


@router.get("/admin/token-usage/daily")
async def token_usage_daily(current_user: User = Depends(get_current_user)):
    return {"daily": []}


@router.get("/admin/token-usage/by-conversation")
async def token_usage_by_conversation(current_user: User = Depends(get_current_user)):
    return {"conversations": []}


@router.get("/admin/token-usage/user/{user_id}")
async def token_usage_user(user_id: int, current_user: User = Depends(get_current_user)):
    return {"user_id": user_id, "tokens": 0}


@router.post("/admin/token-usage/refresh-stats")
async def refresh_token_stats(current_user: User = Depends(get_current_user)):
    return {"ok": True}


# ── DIAGNOSTICS ───────────────────────────────────────────────────────────────

@router.get("/diagnostics/snmpwalk")
async def snmpwalk(
    host: str = "localhost",
    community: str = "public",
    oid: str = "1.3.6.1.2.1.1",
    current_user: User = Depends(get_current_user),
):
    import subprocess
    try:
        result = subprocess.run(
            ["snmpwalk", "-v2c", "-c", community, host, oid],
            capture_output=True, text=True, timeout=10
        )
        return {"output": result.stdout or result.stderr, "host": host}
    except FileNotFoundError:
        return {"output": "snmpwalk not installed", "host": host}
    except Exception as e:
        return {"output": str(e), "host": host}


# ── VERSION / HEALTH ──────────────────────────────────────────────────────────

@router.get("/version")
async def get_version():
    return {"backend": "1.0.0", "frontend": "1.0.38", "worker": "1.0.9"}
