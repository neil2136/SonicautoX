from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Optional
from datetime import datetime, timezone

from app.core.database import get_db
from app.core.config import settings
from app.models.vmhost import VMHost, EnvVarTemplate
from app.models.user import User
from app.api.v1.schemas.vmhost import (
    VMHostCreate, VMHostUpdate, VMHostRead, VMHostStatusRead,
    EnvVarUpdate,
    EnvVarTemplateCreate, EnvVarTemplateUpdate, EnvVarTemplateRead,
)
from app.api.v1.deps import get_current_active_user, get_current_superuser

router = APIRouter()


# =====================================================================
# Helper: SSH connectivity test
# =====================================================================

async def _test_ssh(host: VMHost) -> str:
    try:
        import asyncssh
        async with asyncssh.connect(
            host.ip,
            username=host.username or host.init_username,
            password=host.password_encrypted or host.init_password,
            known_hosts=None,
            connect_timeout=settings.SSH_CONNECT_TIMEOUT,
        ) as conn:
            await conn.run("echo ok", timeout=5)
        return "online"
    except Exception:
        return "offline"


# =====================================================================
# VM Hosts — collection endpoints
# =====================================================================

@router.get("/vm-hosts", response_model=list[VMHostRead])
async def list_vm_hosts(
    zone: Optional[str] = None,
    type: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    q = select(VMHost)
    if zone:
        q = q.where(VMHost.zone == zone)
    if type:
        q = q.where(VMHost.type == type)
    result = await db.execute(q)
    return result.scalars().all()


@router.post("/vm-hosts", response_model=VMHostRead, status_code=201)
async def create_vm_host(
    body: VMHostCreate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    host = VMHost(**body.model_dump())
    db.add(host)
    await db.commit()
    await db.refresh(host)
    return host


@router.get("/vm-hosts/status", response_model=list[VMHostStatusRead])
async def list_vm_host_status(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    """Return SSH status snapshot from DB (no live probing)."""
    result = await db.execute(select(VMHost))
    return result.scalars().all()


@router.get("/vm-hosts/testbed-assignments")
async def list_testbed_assignments(
    _: User = Depends(get_current_active_user),
):
    """Placeholder — testbed assignment queries not yet implemented."""
    return []


@router.get("/vm-hosts/appliance-connections")
async def list_appliance_connections(
    _: User = Depends(get_current_active_user),
):
    """Placeholder — appliance connection queries not yet implemented."""
    return []


@router.post("/vm-hosts/deploy-ssh-keys")
async def deploy_ssh_keys(
    _: User = Depends(get_current_active_user),
):
    """Placeholder — SSH key deployment not yet implemented."""
    return {"status": "not_implemented"}


# =====================================================================
# VM Hosts — item endpoints (must come AFTER specific paths above)
# =====================================================================

@router.get("/vm-hosts/{host_id}", response_model=VMHostRead)
async def get_vm_host(
    host_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(VMHost).where(VMHost.id == host_id))
    host = result.scalar_one_or_none()
    if not host:
        raise HTTPException(status_code=404, detail="VMHost not found")
    return host


@router.put("/vm-hosts/{host_id}", response_model=VMHostRead)
async def update_vm_host(
    host_id: int,
    body: VMHostUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(VMHost).where(VMHost.id == host_id))
    host = result.scalar_one_or_none()
    if not host:
        raise HTTPException(status_code=404, detail="VMHost not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(host, field, value)
    await db.commit()
    await db.refresh(host)
    return host


@router.delete("/vm-hosts/{host_id}", status_code=204)
async def delete_vm_host(
    host_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_superuser),
):
    result = await db.execute(select(VMHost).where(VMHost.id == host_id))
    host = result.scalar_one_or_none()
    if not host:
        raise HTTPException(status_code=404, detail="VMHost not found")
    await db.delete(host)
    await db.commit()


@router.post("/vm-hosts/{host_id}/test-connection")
async def test_connection(
    host_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(VMHost).where(VMHost.id == host_id))
    host = result.scalar_one_or_none()
    if not host:
        raise HTTPException(status_code=404, detail="VMHost not found")

    status = await _test_ssh(host)
    host.ssh_status = status
    host.last_ssh_check = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(host)
    return {"host_id": host_id, "ssh_status": status, "last_ssh_check": host.last_ssh_check}


@router.post("/vm-hosts/{host_id}/run-setup")
async def run_setup(
    host_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    """Placeholder — setup job queuing not yet implemented."""
    result = await db.execute(select(VMHost).where(VMHost.id == host_id))
    host = result.scalar_one_or_none()
    if not host:
        raise HTTPException(status_code=404, detail="VMHost not found")
    return {"status": "queued", "host_id": host_id}


@router.post("/vm-hosts/{host_id}/retry-setup")
async def retry_setup(
    host_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    """Placeholder — setup retry not yet implemented."""
    result = await db.execute(select(VMHost).where(VMHost.id == host_id))
    host = result.scalar_one_or_none()
    if not host:
        raise HTTPException(status_code=404, detail="VMHost not found")
    return {"status": "queued", "host_id": host_id}


from pydantic import BaseModel as _BaseModel

class _ApplyTemplateRequest(_BaseModel):
    template_id: int


@router.post("/vm-hosts/{host_id}/apply-env-template", response_model=VMHostRead)
async def apply_env_template(
    host_id: int,
    body: _ApplyTemplateRequest,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    """Apply an EnvVarTemplate's variables to the host's env_vars and set setup_status=ready."""
    result = await db.execute(select(VMHost).where(VMHost.id == host_id))
    host = result.scalar_one_or_none()
    if not host:
        raise HTTPException(status_code=404, detail="VMHost not found")

    tpl_result = await db.execute(select(EnvVarTemplate).where(EnvVarTemplate.id == body.template_id))
    tpl = tpl_result.scalar_one_or_none()
    if not tpl:
        raise HTTPException(status_code=404, detail="EnvVarTemplate not found")

    # Merge template variables into host env_vars
    current = dict(host.env_vars or {})
    for item in (tpl.variables or []):
        key = item.get("key") or item.get("name")
        value = item.get("value", "")
        if key:
            current[key] = value
    host.env_vars = current
    host.setup_status = "ready"
    await db.commit()
    await db.refresh(host)
    return host


@router.get("/vm-hosts/{host_id}/env-vars-full")
async def get_env_vars_full(
    host_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    """Return host env_vars plus container env vars fetched live via SSH."""
    from app.api.v1.endpoints.vmhost_docker import _ssh_run, parse_docker_json_lines
    import json as _json

    result = await db.execute(select(VMHost).where(VMHost.id == host_id))
    host = result.scalar_one_or_none()
    if not host:
        raise HTTPException(status_code=404, detail="VMHost not found")

    host_env = host.env_vars or {}

    # Fetch live env vars from running containers via SSH
    container_envs = []
    if host.ip and (host.username or host.init_username):
        try:
            res = await _ssh_run(host, "docker ps --format '{{json .}}'")
            containers = parse_docker_json_lines(res.get("stdout", ""))
            for c in containers:
                cid = c.get("ID") or c.get("Id", "")
                cname = c.get("Names") or c.get("Name", cid)
                if not cid:
                    continue
                env_res = await _ssh_run(host, f"docker inspect --format '{{{{json .Config.Env}}}}' {cid}")
                env_list = []
                try:
                    raw = _json.loads(env_res.get("stdout", "").strip())
                    for item in (raw or []):
                        if "=" in item:
                            k, v = item.split("=", 1)
                            env_list.append({"key": k, "value": v})
                except Exception:
                    pass
                container_envs.append({"name": cname, "env_vars": env_list})
        except Exception:
            pass

    return {
        "host_id": host_id,
        "host_name": host.name,
        "host_env_vars": host_env,
        "container_envs": container_envs,
    }


@router.get("/vm-hosts/{host_id}/env-vars")
async def get_env_vars(
    host_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(VMHost).where(VMHost.id == host_id))
    host = result.scalar_one_or_none()
    if not host:
        raise HTTPException(status_code=404, detail="VMHost not found")
    return host.env_vars or {}


@router.patch("/vm-hosts/{host_id}/env-vars")
async def update_env_vars(
    host_id: int,
    body: EnvVarUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(VMHost).where(VMHost.id == host_id))
    host = result.scalar_one_or_none()
    if not host:
        raise HTTPException(status_code=404, detail="VMHost not found")
    # Merge: keep existing keys, overwrite/add incoming keys
    current = host.env_vars or {}
    current.update(body.env_vars)
    host.env_vars = current
    await db.commit()
    await db.refresh(host)
    return host.env_vars


@router.get("/vm-hosts/{host_id}/ssh-credentials")
async def get_ssh_credentials(
    host_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    """Return SSH connection info without exposing passwords."""
    result = await db.execute(select(VMHost).where(VMHost.id == host_id))
    host = result.scalar_one_or_none()
    if not host:
        raise HTTPException(status_code=404, detail="VMHost not found")
    return {
        "username": host.username or host.init_username,
        "ip": host.ip,
    }


# =====================================================================
# Env Var Templates
# =====================================================================

@router.get("/env-var-templates", response_model=list[EnvVarTemplateRead])
async def list_env_var_templates(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(EnvVarTemplate))
    return result.scalars().all()


@router.post("/env-var-templates", response_model=EnvVarTemplateRead, status_code=201)
async def create_env_var_template(
    body: EnvVarTemplateCreate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    tpl = EnvVarTemplate(**body.model_dump())
    db.add(tpl)
    await db.commit()
    await db.refresh(tpl)
    return tpl


@router.post("/env-var-templates/set-default/{template_id}", response_model=EnvVarTemplateRead)
async def set_default_template(
    template_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(EnvVarTemplate).where(EnvVarTemplate.id == template_id))
    tpl = result.scalar_one_or_none()
    if not tpl:
        raise HTTPException(status_code=404, detail="EnvVarTemplate not found")

    # Clear is_default on all other templates
    all_result = await db.execute(select(EnvVarTemplate).where(EnvVarTemplate.id != template_id))
    for other in all_result.scalars().all():
        other.is_default = False

    tpl.is_default = True
    await db.commit()
    await db.refresh(tpl)
    return tpl


@router.get("/env-var-templates/{template_id}", response_model=EnvVarTemplateRead)
async def get_env_var_template(
    template_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(EnvVarTemplate).where(EnvVarTemplate.id == template_id))
    tpl = result.scalar_one_or_none()
    if not tpl:
        raise HTTPException(status_code=404, detail="EnvVarTemplate not found")
    return tpl


@router.put("/env-var-templates/{template_id}", response_model=EnvVarTemplateRead)
async def update_env_var_template(
    template_id: int,
    body: EnvVarTemplateUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(EnvVarTemplate).where(EnvVarTemplate.id == template_id))
    tpl = result.scalar_one_or_none()
    if not tpl:
        raise HTTPException(status_code=404, detail="EnvVarTemplate not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(tpl, field, value)
    await db.commit()
    await db.refresh(tpl)
    return tpl


@router.delete("/env-var-templates/{template_id}", status_code=204)
async def delete_env_var_template(
    template_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_superuser),
):
    result = await db.execute(select(EnvVarTemplate).where(EnvVarTemplate.id == template_id))
    tpl = result.scalar_one_or_none()
    if not tpl:
        raise HTTPException(status_code=404, detail="EnvVarTemplate not found")
    await db.delete(tpl)
    await db.commit()
