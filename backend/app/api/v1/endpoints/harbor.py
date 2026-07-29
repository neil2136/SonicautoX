import warnings
import httpx
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.models.harbor import SystemSetting, HarborRegistry
from app.models.user import User
from app.api.v1.deps import get_current_active_user, get_current_superuser
from app.api.v1.schemas.harbor import (
    HarborConfig,
    HarborConfigRead,
    HarborTestRequest,
    HarborTestResult,
    HarborImageSearchRequest,
    HarborImageSearchResult,
    HarborRepository,
    HarborRegistryCreate,
    HarborRegistryUpdate,
    HarborRegistryRead,
    HealthResult,
)

warnings.filterwarnings("ignore")

router = APIRouter()


# ---------------------------------------------------------------------------
# Helper utilities
# ---------------------------------------------------------------------------

async def get_harbor_config(db: AsyncSession) -> dict:
    """Get Harbor config from system_settings table."""
    result = await db.execute(select(SystemSetting).where(SystemSetting.key == "harbor"))
    setting = result.scalar_one_or_none()
    if setting and setting.value:
        return setting.value
    return {"harbor_url": "", "harbor_username": "", "harbor_password": ""}


async def probe_harbor(url: str, username: str, password: str) -> dict:
    """Test Harbor connectivity via /api/v2.0/systeminfo."""
    try:
        async with httpx.AsyncClient(verify=False, timeout=10) as client:
            resp = await client.get(
                f"{url.rstrip('/')}/api/v2.0/systeminfo",
                auth=(username, password) if username else None,
            )
            if resp.status_code == 200:
                data = resp.json()
                return {
                    "success": True,
                    "message": "Connection successful",
                    "version": data.get("harbor_version", "unknown"),
                }
            elif resp.status_code == 401:
                return {"success": False, "message": "Authentication failed", "version": None}
            else:
                return {"success": False, "message": f"HTTP {resp.status_code}", "version": None}
    except Exception as e:
        return {"success": False, "message": str(e), "version": None}


async def get_registry_or_404(registry_id: int, db: AsyncSession) -> HarborRegistry:
    result = await db.execute(select(HarborRegistry).where(HarborRegistry.id == registry_id))
    reg = result.scalar_one_or_none()
    if not reg:
        raise HTTPException(status_code=404, detail="Harbor registry not found")
    return reg


def parse_repo(r: dict) -> HarborRepository:
    name = r.get("name", "")
    parts = name.split("/", 1)
    return HarborRepository(
        name=name,
        project=parts[0] if len(parts) > 1 else None,
        pull_count=r.get("pull_count"),
        artifact_count=r.get("artifact_count"),
        update_time=r.get("update_time"),
        description=r.get("description"),
    )


# ---------------------------------------------------------------------------
# Settings endpoints
# ---------------------------------------------------------------------------

@router.get("/settings/harbor", response_model=HarborConfigRead)
async def get_harbor_settings(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Read Harbor config from system_settings."""
    cfg = await get_harbor_config(db)
    return HarborConfigRead(
        harbor_url=cfg.get("harbor_url", ""),
        harbor_username=cfg.get("harbor_username", ""),
        harbor_password=cfg.get("harbor_password", ""),
    )


@router.put("/settings/harbor", response_model=HarborConfigRead)
async def update_harbor_settings(
    body: HarborConfig,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Upsert Harbor config in system_settings."""
    result = await db.execute(select(SystemSetting).where(SystemSetting.key == "harbor"))
    setting = result.scalar_one_or_none()
    if setting:
        setting.value = body.model_dump()
    else:
        setting = SystemSetting(key="harbor", value=body.model_dump())
        db.add(setting)
    await db.commit()
    return HarborConfigRead(**body.model_dump())


@router.post("/settings/test-harbor", response_model=HarborTestResult)
async def test_harbor_settings(
    body: HarborTestRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Test Harbor connectivity. If body fields are None, merge from DB config."""
    db_cfg = await get_harbor_config(db)

    url = body.harbor_url if body.harbor_url is not None else db_cfg.get("harbor_url", "")
    username = body.harbor_username if body.harbor_username is not None else db_cfg.get("harbor_username", "")
    password = body.harbor_password if body.harbor_password is not None else db_cfg.get("harbor_password", "")

    if not url:
        return HarborTestResult(success=False, message="Harbor URL is not configured")

    result = await probe_harbor(url, username, password)
    return HarborTestResult(**result)


# ---------------------------------------------------------------------------
# Harbor Images endpoints
# ---------------------------------------------------------------------------

@router.post("/containers/harbor/images", response_model=HarborImageSearchResult)
async def search_harbor_images(
    body: HarborImageSearchRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Search Harbor repositories using the v2 API."""
    cfg = await get_harbor_config(db)
    harbor_url = cfg.get("harbor_url", "")

    if not harbor_url:
        return HarborImageSearchResult(
            repositories=[],
            total=0,
            page=body.page,
            page_size=body.page_size,
        )

    try:
        async with httpx.AsyncClient(verify=False, timeout=15) as client:
            params: dict = {"page": body.page, "page_size": body.page_size}
            if body.query:
                params["q"] = f"name=~{body.query}"
            username = cfg.get("harbor_username", "")
            password = cfg.get("harbor_password", "")
            resp = await client.get(
                f"{harbor_url.rstrip('/')}/api/v2.0/repositories",
                params=params,
                auth=(username, password) if username else None,
            )
            total = int(resp.headers.get("x-total-count", 0))
            repos_raw = resp.json() if resp.status_code == 200 else []
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Harbor API error: {str(e)}")

    repositories = [parse_repo(r) for r in repos_raw]
    return HarborImageSearchResult(
        repositories=repositories,
        total=total,
        page=body.page,
        page_size=body.page_size,
    )


@router.post("/containers/harbor/test", response_model=HarborTestResult)
async def test_harbor_container(
    body: HarborTestRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Test Harbor connectivity using the provided config (or DB config if fields are None)."""
    db_cfg = await get_harbor_config(db)

    url = body.harbor_url if body.harbor_url is not None else db_cfg.get("harbor_url", "")
    username = body.harbor_username if body.harbor_username is not None else db_cfg.get("harbor_username", "")
    password = body.harbor_password if body.harbor_password is not None else db_cfg.get("harbor_password", "")

    if not url:
        return HarborTestResult(success=False, message="Harbor URL is not configured")

    result = await probe_harbor(url, username, password)
    return HarborTestResult(**result)


# ---------------------------------------------------------------------------
# Harbor Registries endpoints
# ---------------------------------------------------------------------------

@router.get("/automation/harbor/registries", response_model=List[HarborRegistryRead])
async def list_harbor_registries(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """List all active Harbor registries."""
    result = await db.execute(
        select(HarborRegistry).where(HarborRegistry.is_active == True)
    )
    return result.scalars().all()


@router.post("/automation/harbor/registries", response_model=HarborRegistryRead, status_code=201)
async def create_harbor_registry(
    body: HarborRegistryCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Create a new Harbor registry. If is_default=True, clears other defaults first."""
    if body.is_default:
        # Clear existing defaults
        result = await db.execute(
            select(HarborRegistry).where(HarborRegistry.is_default == True)
        )
        for existing in result.scalars().all():
            existing.is_default = False

    registry = HarborRegistry(**body.model_dump())
    db.add(registry)
    await db.commit()
    await db.refresh(registry)
    return registry


@router.get("/automation/harbor/registries/{registry_id}/health", response_model=HealthResult)
async def check_registry_health(
    registry_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Test connectivity for a specific Harbor registry."""
    reg = await get_registry_or_404(registry_id, db)
    result = await probe_harbor(reg.url, reg.username or "", reg.password or "")
    return HealthResult(healthy=result["success"], message=result["message"])


@router.delete("/automation/harbor/registries/{registry_id}", status_code=204)
async def delete_harbor_registry(
    registry_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_superuser),
):
    """Delete a Harbor registry (superuser only)."""
    reg = await get_registry_or_404(registry_id, db)
    await db.delete(reg)
    await db.commit()
