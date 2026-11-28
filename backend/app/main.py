import asyncio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from app.core.config import settings
from app.api.v1.router import api_router
from app.api.v1.endpoints.ssh_terminal import router as ssh_router


async def _load_ai_settings_to_env():
    """Load persisted AI provider config from DB into env vars at startup."""
    import os
    try:
        from app.core.database import AsyncSessionLocal as async_session_maker
        from app.models.harbor import SystemSetting
        from sqlalchemy import select
        async with async_session_maker() as db:
            r = await db.execute(select(SystemSetting).where(SystemSetting.key == "ai_api"))
            s = r.scalar_one_or_none()
            if s and s.value:
                cfg = s.value
                if cfg.get("api_key"):
                    os.environ["GLM_API_KEY"] = cfg["api_key"]
                if cfg.get("model"):
                    os.environ["GLM_MODEL"] = cfg["model"]
                if cfg.get("provider"):
                    os.environ["AI_PROVIDER"] = cfg["provider"]
                if cfg.get("base_url"):
                    os.environ["AI_BASE_URL"] = cfg["base_url"]
    except Exception:
        pass  # non-fatal; defaults from env/hardcoded key will be used


@asynccontextmanager
async def lifespan(app: FastAPI):
    await _load_ai_settings_to_env()
    from app.core.result_consumer import start_result_consumer
    task = asyncio.create_task(start_result_consumer())
    from app.services.framework_sync_service import periodic_sync_loop
    sync_task = asyncio.create_task(periodic_sync_loop())
    try:
        yield
    finally:
        task.cancel()
        sync_task.cancel()
        for t in (task, sync_task):
            try:
                await t
            except asyncio.CancelledError:
                pass


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.API_V1_STR)
app.include_router(ssh_router)  # WebSocket routes at /ws/ssh/...


@app.get("/health")
async def health():
    return {"status": "ok", "version": settings.VERSION}
