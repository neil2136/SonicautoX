from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload
from typing import Optional, List
from datetime import datetime, timezone

from app.core.database import get_db
from app.models.node import Node, NodeTemplate
from app.models.user import User
from app.api.v1.schemas.node import (
    NodeCreate, NodeUpdate, NodeRead, NodeFullRead,
    NodeTemplateCreate, NodeTemplateUpdate, NodeTemplateRead,
    NodeReservationPatch, NodeImportResult,
)
from app.api.v1.deps import get_current_active_user, get_current_superuser

router = APIRouter()


# ============================================================
# Node Templates (8 endpoints)
# ============================================================

@router.get("/node-templates", response_model=list[NodeTemplateRead])
async def list_templates(
    node_type: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    q = select(NodeTemplate)
    if node_type:
        q = q.where(NodeTemplate.node_type == node_type)
    result = await db.execute(q)
    return result.scalars().all()


@router.post("/node-templates", response_model=NodeTemplateRead, status_code=201)
async def create_template(
    body: NodeTemplateCreate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    tpl = NodeTemplate(**body.model_dump())
    db.add(tpl)
    await db.commit()
    await db.refresh(tpl)
    return tpl


@router.post("/node-templates/set-default/{template_id}", response_model=NodeTemplateRead)
async def set_default_template(
    template_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(NodeTemplate).where(NodeTemplate.id == template_id))
    tpl = result.scalar_one_or_none()
    if not tpl:
        raise HTTPException(status_code=404, detail="Template not found")
    # Clear is_default on all other templates of same node_type
    await db.execute(
        update(NodeTemplate)
        .where(NodeTemplate.node_type == tpl.node_type, NodeTemplate.id != template_id)
        .values(is_default=False)
    )
    tpl.is_default = True
    await db.commit()
    await db.refresh(tpl)
    return tpl


@router.get("/node-templates/{template_id}", response_model=NodeTemplateRead)
async def get_template(
    template_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(NodeTemplate).where(NodeTemplate.id == template_id))
    tpl = result.scalar_one_or_none()
    if not tpl:
        raise HTTPException(status_code=404, detail="Template not found")
    return tpl


@router.put("/node-templates/{template_id}", response_model=NodeTemplateRead)
async def update_template(
    template_id: int,
    body: NodeTemplateUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(NodeTemplate).where(NodeTemplate.id == template_id))
    tpl = result.scalar_one_or_none()
    if not tpl:
        raise HTTPException(status_code=404, detail="Template not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(tpl, field, value)
    await db.commit()
    await db.refresh(tpl)
    return tpl


@router.delete("/node-templates/{template_id}", status_code=204)
async def delete_template(
    template_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_superuser),
):
    result = await db.execute(select(NodeTemplate).where(NodeTemplate.id == template_id))
    tpl = result.scalar_one_or_none()
    if not tpl:
        raise HTTPException(status_code=404, detail="Template not found")
    await db.delete(tpl)
    await db.commit()
    return Response(status_code=204)


# ============================================================
# Nodes (12 endpoints)
# ============================================================

@router.get("/nodes/export/json", response_model=list[NodeRead])
async def export_nodes_json(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    """Export all nodes as JSON list."""
    result = await db.execute(select(Node))
    return result.scalars().all()


@router.post("/nodes/import/json", response_model=NodeImportResult, status_code=201)
async def import_nodes_json(
    body: List[NodeCreate],
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    """Bulk import nodes from JSON list; skip nodes with duplicate names."""
    # Get existing names
    result = await db.execute(select(Node.name))
    existing_names = {row[0] for row in result.fetchall()}

    created = 0
    skipped = 0
    for node_data in body:
        if node_data.name in existing_names:
            skipped += 1
            continue
        node = Node(**node_data.model_dump())
        db.add(node)
        existing_names.add(node_data.name)
        created += 1

    await db.commit()
    return NodeImportResult(created=created, skipped=skipped)


@router.get("/nodes", response_model=list[NodeRead])
async def list_nodes(
    node_type: Optional[str] = None,
    reservation_status: Optional[str] = None,
    owner_id: Optional[int] = None,
    is_active: Optional[bool] = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    q = select(Node)
    if node_type:
        q = q.where(Node.node_type == node_type)
    if reservation_status:
        q = q.where(Node.reservation_status == reservation_status)
    if owner_id is not None:
        q = q.where(Node.owner_id == owner_id)
    if is_active is not None:
        q = q.where(Node.is_active == is_active)
    result = await db.execute(q)
    return result.scalars().all()


@router.post("/nodes", response_model=NodeRead, status_code=201)
async def create_node(
    body: NodeCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    data = body.model_dump()
    # Auto-set created_by_id if not provided
    if data.get("created_by_id") is None:
        data["created_by_id"] = current_user.id
    node = Node(**data)
    db.add(node)
    await db.commit()
    await db.refresh(node)
    return node


@router.get("/nodes/{node_id}/full", response_model=NodeFullRead)
async def get_node_full(
    node_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    """Node detail with template expanded."""
    result = await db.execute(
        select(Node)
        .options(selectinload(Node.template))
        .where(Node.id == node_id)
    )
    node = result.scalar_one_or_none()
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    return node


@router.get("/nodes/{node_id}", response_model=NodeRead)
async def get_node(
    node_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(Node).where(Node.id == node_id))
    node = result.scalar_one_or_none()
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    return node


@router.put("/nodes/{node_id}", response_model=NodeRead)
async def update_node(
    node_id: int,
    body: NodeUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(Node).where(Node.id == node_id))
    node = result.scalar_one_or_none()
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(node, field, value)
    await db.commit()
    await db.refresh(node)
    return node


@router.delete("/nodes/{node_id}", status_code=204)
async def delete_node(
    node_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_superuser),
):
    result = await db.execute(select(Node).where(Node.id == node_id))
    node = result.scalar_one_or_none()
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    await db.delete(node)
    await db.commit()
    return Response(status_code=204)


@router.post("/nodes/{node_id}/test-connect")
async def test_connect(
    node_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(Node).where(Node.id == node_id))
    node = result.scalar_one_or_none()
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    return {"status": "not_implemented", "node_id": node_id}


@router.post("/nodes/{node_id}/test-ssh", response_model=NodeRead)
async def test_ssh(
    node_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    """Test SSH connectivity; set reservation_status=available on success, pending on failure."""
    result = await db.execute(select(Node).where(Node.id == node_id))
    node = result.scalar_one_or_none()
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")

    from app.core.config import settings
    ssh_status = "pending"
    if node.ip_address:
        try:
            import asyncssh
            async with asyncssh.connect(
                node.ip_address,
                port=node.port or 22,
                username=node.ssh_username or node.username,
                password=node.ssh_password or node.password,
                known_hosts=None,
                connect_timeout=settings.SSH_CONNECT_TIMEOUT,
            ) as conn:
                await conn.run("echo ok", timeout=5)
            ssh_status = "available"
        except Exception:
            ssh_status = "pending"

    node.reservation_status = ssh_status
    await db.commit()
    await db.refresh(node)
    return node


@router.patch("/nodes/{node_id}/reservation", response_model=NodeRead)
async def patch_node_reservation(
    node_id: int,
    body: NodeReservationPatch,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    """Update reservation status of a node."""
    result = await db.execute(select(Node).where(Node.id == node_id))
    node = result.scalar_one_or_none()
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")

    node.reservation_status = body.reservation_status
    if body.reserved_by_id is not None:
        node.reserved_by_id = body.reserved_by_id
    if body.reserved_until is not None:
        node.reserved_until = body.reserved_until
    if body.reservation_notes is not None:
        node.reservation_notes = body.reservation_notes
    if body.reservation_status == "reserved":
        node.reserved_at = datetime.now(timezone.utc)
    elif body.reservation_status == "available":
        node.reserved_at = None
        node.reserved_until = None
        node.reserved_by_id = None
        node.reservation_notes = None

    await db.commit()
    await db.refresh(node)
    return node


# ============================================================
# Network topology (2 endpoints)
# ============================================================

@router.get("/network/firewalls/nodes", response_model=list[NodeRead])
async def list_firewall_nodes(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    """List all nodes with node_type='firewall'."""
    result = await db.execute(select(Node).where(Node.node_type == "firewall"))
    return result.scalars().all()


@router.get("/network/topology", response_model=list[NodeRead])
async def get_network_topology(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    """Return all nodes with their interfaces for topology visualization."""
    result = await db.execute(select(Node))
    return result.scalars().all()
