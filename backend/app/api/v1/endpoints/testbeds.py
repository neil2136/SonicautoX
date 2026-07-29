from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from typing import Optional, Any, Dict
from datetime import datetime, timezone

from app.core.database import get_db
from app.models.testbed import Testbed, TestbedContainer, TestbedWebApp, Lookup
from app.models.node import Node
from app.models.vmhost import VMHost, EnvVarTemplate
from app.models.user import User
from app.api.v1.schemas.testbed import (
    TestbedCreate, TestbedUpdate, TestbedRead,
    TestbedStatusPatch, TestbedReservationPatch,
    TestbedContainerCreate, TestbedContainerUpdate, TestbedContainerRead,
    TestbedWebAppCreate, TestbedWebAppUpdate, TestbedWebAppRead,
    LookupCreate, LookupUpdate, LookupRead,
)
from app.api.v1.deps import get_current_active_user, get_current_superuser

router = APIRouter()


# =====================================================================
# Helper
# =====================================================================

async def _get_testbed_full(db: AsyncSession, testbed_id: int) -> Testbed:
    """Load a testbed with all relationships eagerly."""
    result = await db.execute(
        select(Testbed)
        .options(
            selectinload(Testbed.nodes),
            selectinload(Testbed.vm_hosts),
            selectinload(Testbed.containers),
            selectinload(Testbed.web_apps),
        )
        .where(Testbed.id == testbed_id)
    )
    testbed = result.scalar_one_or_none()
    if not testbed:
        raise HTTPException(status_code=404, detail="Testbed not found")
    return testbed


# =====================================================================
# Testbeds — collection endpoints
# =====================================================================

@router.get("/testbeds/context")
async def get_testbeds_context(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    """Return simplified JSON of all testbeds for AI context."""
    result = await db.execute(
        select(Testbed)
        .options(
            selectinload(Testbed.nodes),
            selectinload(Testbed.vm_hosts),
            selectinload(Testbed.containers),
            selectinload(Testbed.web_apps),
        )
    )
    testbeds = result.scalars().all()
    context = []
    for tb in testbeds:
        context.append({
            "id": tb.id,
            "name": tb.name,
            "status": tb.status,
            "testbed_type": tb.testbed_type,
            "visibility": tb.visibility,
            "owner_id": tb.owner_id,
            "reserved_by_id": tb.reserved_by_id,
            "reserved_until": tb.reserved_until.isoformat() if tb.reserved_until else None,
            "node_count": len(tb.nodes),
            "vm_host_count": len(tb.vm_hosts),
            "container_count": len(tb.containers),
            "nodes": [{"id": n.id, "name": n.name, "node_type": n.node_type} for n in tb.nodes],
            "vm_hosts": [{"id": h.id, "name": h.name} for h in tb.vm_hosts],
        })
    return context


@router.get("/testbeds", response_model=list[TestbedRead])
async def list_testbeds(
    status: Optional[str] = None,
    testbed_type: Optional[str] = None,
    owner_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    q = select(Testbed).options(
        selectinload(Testbed.nodes),
        selectinload(Testbed.vm_hosts),
        selectinload(Testbed.containers),
        selectinload(Testbed.web_apps),
    )
    if status:
        q = q.where(Testbed.status == status)
    if testbed_type:
        q = q.where(Testbed.testbed_type == testbed_type)
    if owner_id:
        q = q.where(Testbed.owner_id == owner_id)
    result = await db.execute(q)
    return result.scalars().all()


@router.post("/testbeds", response_model=TestbedRead, status_code=201)
async def create_testbed(
    body: TestbedCreate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    testbed = Testbed(**body.model_dump())
    db.add(testbed)
    await db.commit()
    return await _get_testbed_full(db, testbed.id)


# =====================================================================
# Testbeds — item endpoints (/{id} AFTER specific paths)
# =====================================================================

@router.get("/testbeds/{testbed_id}", response_model=TestbedRead)
async def get_testbed(
    testbed_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    return await _get_testbed_full(db, testbed_id)


@router.put("/testbeds/{testbed_id}", response_model=TestbedRead)
async def update_testbed(
    testbed_id: int,
    body: TestbedUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    testbed = await _get_testbed_full(db, testbed_id)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(testbed, field, value)
    await db.commit()
    return await _get_testbed_full(db, testbed_id)


@router.delete("/testbeds/{testbed_id}", status_code=204)
async def delete_testbed(
    testbed_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_superuser),
):
    testbed = await _get_testbed_full(db, testbed_id)
    await db.delete(testbed)
    await db.commit()


@router.patch("/testbeds/{testbed_id}/status", response_model=TestbedRead)
async def patch_testbed_status(
    testbed_id: int,
    body: TestbedStatusPatch,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    testbed = await _get_testbed_full(db, testbed_id)
    testbed.status = body.status
    await db.commit()
    return await _get_testbed_full(db, testbed_id)


@router.post("/testbeds/{testbed_id}/reserve", response_model=TestbedRead)
async def reserve_testbed(
    testbed_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    testbed = await _get_testbed_full(db, testbed_id)
    if testbed.status != "available":
        raise HTTPException(
            status_code=400,
            detail=f"Testbed is {testbed.status}, cannot reserve",
        )
    testbed.status = "reserved"
    testbed.reserved_by_id = current_user.id
    testbed.reserved_at = datetime.now(timezone.utc)
    await db.commit()
    return await _get_testbed_full(db, testbed_id)


@router.post("/testbeds/{testbed_id}/release", response_model=TestbedRead)
async def release_testbed(
    testbed_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    testbed = await _get_testbed_full(db, testbed_id)
    if testbed.status not in ("reserved", "in-use"):
        raise HTTPException(
            status_code=400,
            detail=f"Testbed is {testbed.status}, cannot release",
        )
    testbed.status = "available"
    testbed.reserved_by_id = None
    testbed.reserved_at = None
    testbed.reserved_until = None
    await db.commit()
    return await _get_testbed_full(db, testbed_id)


@router.patch("/testbeds/{testbed_id}/reservation", response_model=TestbedRead)
async def patch_testbed_reservation(
    testbed_id: int,
    body: TestbedReservationPatch,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    """Admin: forcefully update reservation fields."""
    testbed = await _get_testbed_full(db, testbed_id)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(testbed, field, value)
    # If setting reserved status and no reserved_at yet, stamp it
    if body.status == "reserved" and not testbed.reserved_at:
        testbed.reserved_at = datetime.now(timezone.utc)
    await db.commit()
    return await _get_testbed_full(db, testbed_id)


@router.post("/testbeds/{testbed_id}/apply-env-template")
async def apply_env_template_to_testbed(
    testbed_id: int,
    body: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    """Apply an EnvVarTemplate to all VM hosts in this testbed and store overrides on the testbed."""
    testbed = await _get_testbed_full(db, testbed_id)
    template_id = body.get("template_id")
    overrides: Dict[str, str] = body.get("overrides", {})

    tpl_result = await db.execute(select(EnvVarTemplate).where(EnvVarTemplate.id == template_id))
    tpl = tpl_result.scalar_one_or_none()
    if not tpl:
        raise HTTPException(status_code=404, detail="EnvVarTemplate not found")

    # Build merged vars: template base + overrides
    merged: Dict[str, str] = {}
    for item in (tpl.variables or []):
        key = item.get("key") or item.get("name")
        value = item.get("value", "")
        if key:
            merged[key] = value
    merged.update(overrides)

    # Apply to each VM host in the testbed
    host_ids = [h.id for h in testbed.vm_hosts]
    if host_ids:
        result = await db.execute(select(VMHost).where(VMHost.id.in_(host_ids)))
        hosts = result.scalars().all()
        for host in hosts:
            current = dict(host.env_vars or {})
            current.update(merged)
            host.env_vars = current
            host.setup_status = "ready"

    # Save overrides on testbed env_vars
    tb_vars = dict(testbed.env_vars or {})
    tb_vars.update(overrides)
    testbed.env_vars = tb_vars

    await db.commit()
    return {"applied_to_hosts": len(host_ids), "template": tpl.name, "vars_count": len(merged)}


@router.post("/testbeds/{testbed_id}/add-node", response_model=TestbedRead)
async def add_node_to_testbed(
    testbed_id: int,
    body: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    node_id = body.get("node_id")
    if not node_id:
        raise HTTPException(status_code=422, detail="node_id is required")
    testbed = await _get_testbed_full(db, testbed_id)
    node_result = await db.execute(select(Node).where(Node.id == node_id))
    node = node_result.scalar_one_or_none()
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    if node not in testbed.nodes:
        testbed.nodes.append(node)
        await db.commit()
    return await _get_testbed_full(db, testbed_id)


@router.post("/testbeds/{testbed_id}/remove-node", response_model=TestbedRead)
async def remove_node_from_testbed(
    testbed_id: int,
    body: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    node_id = body.get("node_id")
    if not node_id:
        raise HTTPException(status_code=422, detail="node_id is required")
    testbed = await _get_testbed_full(db, testbed_id)
    node_result = await db.execute(select(Node).where(Node.id == node_id))
    node = node_result.scalar_one_or_none()
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    if node in testbed.nodes:
        testbed.nodes.remove(node)
        await db.commit()
    return await _get_testbed_full(db, testbed_id)


@router.post("/testbeds/{testbed_id}/add-vmhost", response_model=TestbedRead)
async def add_vmhost_to_testbed(
    testbed_id: int,
    body: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    vm_host_id = body.get("vm_host_id")
    if not vm_host_id:
        raise HTTPException(status_code=422, detail="vm_host_id is required")
    testbed = await _get_testbed_full(db, testbed_id)
    host_result = await db.execute(select(VMHost).where(VMHost.id == vm_host_id))
    host = host_result.scalar_one_or_none()
    if not host:
        raise HTTPException(status_code=404, detail="VMHost not found")
    if host not in testbed.vm_hosts:
        testbed.vm_hosts.append(host)
        await db.commit()
    return await _get_testbed_full(db, testbed_id)


@router.post("/testbeds/{testbed_id}/remove-vmhost", response_model=TestbedRead)
async def remove_vmhost_from_testbed(
    testbed_id: int,
    body: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    vm_host_id = body.get("vm_host_id")
    if not vm_host_id:
        raise HTTPException(status_code=422, detail="vm_host_id is required")
    testbed = await _get_testbed_full(db, testbed_id)
    host_result = await db.execute(select(VMHost).where(VMHost.id == vm_host_id))
    host = host_result.scalar_one_or_none()
    if not host:
        raise HTTPException(status_code=404, detail="VMHost not found")
    if host in testbed.vm_hosts:
        testbed.vm_hosts.remove(host)
        await db.commit()
    return await _get_testbed_full(db, testbed_id)


@router.get("/testbeds/{testbed_id}/worker-env")
async def get_worker_env(
    testbed_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Return merged env_vars: testbed's own vars + all associated nodes' env_vars."""
    testbed = await _get_testbed_full(db, testbed_id)
    merged: Dict[str, Any] = {}
    # Merge node env_vars first (lower priority)
    for node in testbed.nodes:
        if node.env_vars:
            merged.update(node.env_vars)
    # Testbed's own env_vars override node vars
    if testbed.env_vars:
        merged.update(testbed.env_vars)
    return merged


@router.get("/testbeds/{testbed_id}/firewall-credentials")
async def get_firewall_credentials(
    testbed_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    """Return SSH credentials of associated firewall nodes."""
    testbed = await _get_testbed_full(db, testbed_id)
    firewalls = [
        {
            "id": node.id,
            "name": node.name,
            "ip_address": node.ip_address,
            "ssh_username": node.ssh_username or node.username,
        }
        for node in testbed.nodes
        if node.node_type.lower() in ("firewall", "fw")
    ]
    return firewalls


# =====================================================================
# Testbed Containers
# =====================================================================

@router.get("/testbeds/{testbed_id}/containers", response_model=list[TestbedContainerRead])
async def list_containers(
    testbed_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    await _get_testbed_full(db, testbed_id)  # verify testbed exists
    result = await db.execute(
        select(TestbedContainer).where(TestbedContainer.testbed_id == testbed_id)
    )
    return result.scalars().all()


@router.post("/testbeds/{testbed_id}/containers", response_model=TestbedContainerRead, status_code=201)
async def create_container(
    testbed_id: int,
    body: TestbedContainerCreate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    await _get_testbed_full(db, testbed_id)  # verify testbed exists
    container = TestbedContainer(testbed_id=testbed_id, **body.model_dump())
    db.add(container)
    await db.commit()
    await db.refresh(container)
    return container


@router.put("/testbeds/{testbed_id}/containers/{container_id}", response_model=TestbedContainerRead)
async def update_container(
    testbed_id: int,
    container_id: int,
    body: TestbedContainerUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(
        select(TestbedContainer).where(
            TestbedContainer.id == container_id,
            TestbedContainer.testbed_id == testbed_id,
        )
    )
    container = result.scalar_one_or_none()
    if not container:
        raise HTTPException(status_code=404, detail="Container not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(container, field, value)
    await db.commit()
    await db.refresh(container)
    return container


@router.delete("/testbeds/{testbed_id}/containers/{container_id}", status_code=204)
async def delete_container(
    testbed_id: int,
    container_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_superuser),
):
    result = await db.execute(
        select(TestbedContainer).where(
            TestbedContainer.id == container_id,
            TestbedContainer.testbed_id == testbed_id,
        )
    )
    container = result.scalar_one_or_none()
    if not container:
        raise HTTPException(status_code=404, detail="Container not found")
    await db.delete(container)
    await db.commit()


# =====================================================================
# Testbed Web Apps
# =====================================================================

@router.get("/testbeds/{testbed_id}/web-apps", response_model=list[TestbedWebAppRead])
async def list_web_apps(
    testbed_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    await _get_testbed_full(db, testbed_id)  # verify testbed exists
    result = await db.execute(
        select(TestbedWebApp).where(TestbedWebApp.testbed_id == testbed_id)
    )
    return result.scalars().all()


@router.post("/testbeds/{testbed_id}/web-apps", response_model=TestbedWebAppRead, status_code=201)
async def create_web_app(
    testbed_id: int,
    body: TestbedWebAppCreate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    await _get_testbed_full(db, testbed_id)  # verify testbed exists
    web_app = TestbedWebApp(testbed_id=testbed_id, **body.model_dump())
    db.add(web_app)
    await db.commit()
    await db.refresh(web_app)
    return web_app


@router.get("/testbed-web-apps/{app_id}", response_model=TestbedWebAppRead)
async def get_web_app(
    app_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(TestbedWebApp).where(TestbedWebApp.id == app_id))
    app = result.scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=404, detail="WebApp not found")
    return app


@router.put("/testbed-web-apps/{app_id}", response_model=TestbedWebAppRead)
async def update_web_app(
    app_id: int,
    body: TestbedWebAppUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(TestbedWebApp).where(TestbedWebApp.id == app_id))
    app = result.scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=404, detail="WebApp not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(app, field, value)
    await db.commit()
    await db.refresh(app)
    return app


@router.delete("/testbed-web-apps/{app_id}", status_code=204)
async def delete_web_app(
    app_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_superuser),
):
    result = await db.execute(select(TestbedWebApp).where(TestbedWebApp.id == app_id))
    app = result.scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=404, detail="WebApp not found")
    await db.delete(app)
    await db.commit()


# =====================================================================
# Lookups
# =====================================================================

@router.get("/lookups")
async def list_lookups(
    category: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    """
    With ?category=<name>: return list of LookupRead for that category.
    Without category: return dict grouped by category.
    """
    q = select(Lookup).order_by(Lookup.category, Lookup.sort_order, Lookup.value)
    if category:
        q = q.where(Lookup.category == category)
    result = await db.execute(q)
    items = result.scalars().all()

    if category:
        return [LookupRead.model_validate(item) for item in items]

    # Group by category
    grouped: Dict[str, list] = {}
    for item in items:
        cat = item.category
        if cat not in grouped:
            grouped[cat] = []
        grouped[cat].append(LookupRead.model_validate(item))
    return grouped


@router.post("/lookups", response_model=LookupRead, status_code=201)
async def create_lookup(
    body: LookupCreate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    lookup = Lookup(**body.model_dump())
    db.add(lookup)
    await db.commit()
    await db.refresh(lookup)
    return lookup


@router.get("/lookups/{lookup_id}", response_model=LookupRead)
async def get_lookup(
    lookup_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(Lookup).where(Lookup.id == lookup_id))
    lookup = result.scalar_one_or_none()
    if not lookup:
        raise HTTPException(status_code=404, detail="Lookup not found")
    return lookup


@router.put("/lookups/{lookup_id}", response_model=LookupRead)
async def update_lookup(
    lookup_id: int,
    body: LookupUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(Lookup).where(Lookup.id == lookup_id))
    lookup = result.scalar_one_or_none()
    if not lookup:
        raise HTTPException(status_code=404, detail="Lookup not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(lookup, field, value)
    await db.commit()
    await db.refresh(lookup)
    return lookup


@router.delete("/lookups/{lookup_id}", status_code=204)
async def delete_lookup(
    lookup_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_superuser),
):
    result = await db.execute(select(Lookup).where(Lookup.id == lookup_id))
    lookup = result.scalar_one_or_none()
    if not lookup:
        raise HTTPException(status_code=404, detail="Lookup not found")
    await db.delete(lookup)
    await db.commit()
