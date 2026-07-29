from fastapi import APIRouter
from app.core.config import settings

router = APIRouter()


@router.get("/version")
async def get_version():
    return {
        "frontend": "1.0.0",
        "backend": settings.VERSION,
        "worker": "1.0.0",
    }


@router.get("/health")
async def health():
    return {"status": "ok", "version": settings.VERSION}
