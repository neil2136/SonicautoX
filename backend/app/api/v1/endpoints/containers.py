from typing import Optional, List, Dict
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.models.vmhost import VMHost
from app.models.container import ContainerSyntax
from app.models.user import User
from app.api.v1.schemas.container import (
    ContainerSyntaxCreate, ContainerSyntaxUpdate, ContainerSyntaxRead,
    DeployRequest, RunCommandRequest,
)
from app.api.v1.endpoints.vmhost_docker import _ssh_run, get_host_or_404
from app.api.v1.deps import get_current_active_user, get_current_superuser

router = APIRouter()

WORKER_TYPES = [
    {"type": "sonicos", "label": "SonicOS"},
    {"type": "generic", "label": "Generic"},
]


@router.get("/containers/worker-types")
async def get_worker_types(
    current_user: User = Depends(get_current_active_user),
):
    return WORKER_TYPES


class RunCommandWithHostRequest(BaseModel):
    host_id: int
    command: str


@router.post("/containers/run-command")
async def run_command(
    body: RunCommandWithHostRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    host = await get_host_or_404(body.host_id, db)
    res = await _ssh_run(host, body.command)
    return res


class DeployFromDockerHubRequest(BaseModel):
    host_id: int
    image: str
    name: Optional[str] = None
    ports: Optional[List[str]] = None
    env: Optional[Dict[str, str]] = None


@router.post("/containers/deploy-from-dockerhub")
async def deploy_from_dockerhub(
    body: DeployFromDockerHubRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    host = await get_host_or_404(body.host_id, db)
    parts = ["docker run -d"]
    if body.ports:
        for p in body.ports:
            parts.append(f"-p {p}")
    if body.env:
        for k, v in body.env.items():
            parts.append(f"-e {k}={v}")
    if body.name:
        parts.append(f"--name {body.name}")
    parts.append(body.image)
    cmd = " ".join(parts)
    res = await _ssh_run(host, cmd)
    return {"container_id": res["stdout"].strip(), "command": cmd}


class DeployFromHarborRequest(BaseModel):
    host_id: int
    image: str
    harbor_url: Optional[str] = None
    name: Optional[str] = None


@router.post("/containers/deploy-from-harbor")
async def deploy_from_harbor(
    body: DeployFromHarborRequest,
    current_user: User = Depends(get_current_active_user),
):
    return {"status": "not_implemented", "detail": "Harbor integration in Phase 6"}


class DeployScriptRunnerRequest(BaseModel):
    host_id: int
    script: str


@router.post("/containers/deploy-script-runner")
async def deploy_script_runner(
    body: DeployScriptRunnerRequest,
    current_user: User = Depends(get_current_active_user),
):
    return {"status": "not_implemented"}


# ContainerSyntax CRUD
@router.get("/containers/syntax", response_model=List[ContainerSyntaxRead])
async def list_container_syntax(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    result = await db.execute(select(ContainerSyntax).order_by(ContainerSyntax.id.desc()))
    return result.scalars().all()


@router.post("/containers/syntax", response_model=ContainerSyntaxRead)
async def create_container_syntax(
    body: ContainerSyntaxCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    data = body.model_dump()
    if not data.get("created_by"):
        data["created_by"] = current_user.username
    obj = ContainerSyntax(**data)
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.get("/containers/syntax/{syntax_id}", response_model=ContainerSyntaxRead)
async def get_container_syntax(
    syntax_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    result = await db.execute(select(ContainerSyntax).where(ContainerSyntax.id == syntax_id))
    obj = result.scalar_one_or_none()
    if not obj:
        raise HTTPException(status_code=404, detail="ContainerSyntax not found")
    return obj


@router.put("/containers/syntax/{syntax_id}", response_model=ContainerSyntaxRead)
async def update_container_syntax(
    syntax_id: int,
    body: ContainerSyntaxUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    result = await db.execute(select(ContainerSyntax).where(ContainerSyntax.id == syntax_id))
    obj = result.scalar_one_or_none()
    if not obj:
        raise HTTPException(status_code=404, detail="ContainerSyntax not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.delete("/containers/syntax/{syntax_id}", status_code=204)
async def delete_container_syntax(
    syntax_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_superuser),
):
    result = await db.execute(select(ContainerSyntax).where(ContainerSyntax.id == syntax_id))
    obj = result.scalar_one_or_none()
    if not obj:
        raise HTTPException(status_code=404, detail="ContainerSyntax not found")
    await db.delete(obj)
    await db.commit()
