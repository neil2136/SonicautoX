"""Framework sync service — keep the test_framework RAG index fresh.

Phase 1: LocalFrameworkSource. Fingerprint-based change detection.
Future: GitlabFrameworkSource + Celery beat schedule (pseudocode below).

Rebuild is invoked manually via POST /automation/framework/rebuild or
automatically when the checkout fingerprint drifts from the last sync row.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.automation import FrameworkSync
from app.core.framework_source import get_default_source, FrameworkSnapshot
from app.core import rag


async def get_latest_sync(db: AsyncSession) -> FrameworkSync | None:
    r = await db.execute(
        select(FrameworkSync).order_by(FrameworkSync.synced_at.desc()).limit(1)
    )
    return r.scalar_one_or_none()


async def sync_and_index(db: AsyncSession, *, force: bool = False) -> dict[str, Any]:
    """Checkout the framework, record the sync, rebuild RAG if needed.

    Returns {action, snapshot, prior_commit, rag_built}.
    """
    source = get_default_source()
    snap: FrameworkSnapshot = source.checkout()

    prior = await get_latest_sync(db)
    prior_commit = prior.commit_hash if prior else None
    drifted = prior_commit != snap.commit

    source_name = type(source).__name__.lower().replace("frameworksource", "")
    action = "noop"
    rag_built = False

    if force or drifted:
        action = "rebuild" if force else ("drift_rebuild" if drifted else "noop")
        sync_row = FrameworkSync(
            source=source_name,
            commit_hash=snap.commit, file_count=snap.file_count,
            status="indexing",
        )
        db.add(sync_row)
        await db.commit()

        try:
            stats = rag.build_index(snap.path, force=True)
            sync_row.status = "success"
            sync_row.rag_indexed = True
            sync_row.message = f"indexed {stats['chunks']} chunks from {stats['documents']} files"
            rag_built = True
        except Exception as e:
            sync_row.status = "failed"
            sync_row.message = str(e)[:1000]
        await db.commit()
    elif prior and not prior.rag_indexed:
        rag.build_index(snap.path, force=True)
        prior.rag_indexed = True
        prior.status = "success"
        await db.commit()
        action = "index_only"
        rag_built = True

    return {
        "action": action,
        "snapshot": {"path": snap.path, "commit": snap.commit,
                     "version": snap.version, "file_count": snap.file_count},
        "prior_commit": prior_commit,
        "rag_built": rag_built,
    }


async def periodic_sync_loop(interval: int | None = None) -> None:
    """Background task started by app lifespan: poll the framework source
    at a fixed interval and rebuild the RAG index whenever the fingerprint
    drifts (noop otherwise). Works with any FrameworkSource — switches to
    GitlabFrameworkSource transparently once the GitLab source is live.

    Interval: FRAMEWORK_SYNC_INTERVAL env (seconds), default 600.
    Runs once immediately on startup, then sleeps between checks.
    """
    import asyncio
    import os
    from app.core.database import AsyncSessionLocal

    interval = interval or int(os.getenv("FRAMEWORK_SYNC_INTERVAL", "600"))
    while True:
        try:
            async with AsyncSessionLocal() as db:
                await sync_and_index(db)
        except asyncio.CancelledError:
            raise
        except Exception:
            pass  # keep the loop alive on transient errors
        await asyncio.sleep(interval)


# ── FUTURE: Celery beat schedule (pseudocode) ──────────────────────────
# Enable once GitLab source is live:
#
# from celery import Celery
# import os
# app = Celery("framework_sync", broker=os.getenv("REDIS_URL"))
#
# @app.task
# def scheduled_sync():
#     """Every 10 min: pull GitLab, rebuild index on drift."""
#     import asyncio
#     from app.core.database import async_session
#     async def _run():
#         async with async_session() as db:
#             await sync_and_index(db, force=False)
#     asyncio.run(_run())
#
# app.conf.beat_schedule = {
#     "sync-framework": {"task": "scheduled_sync", "schedule": 600.0},
# }
