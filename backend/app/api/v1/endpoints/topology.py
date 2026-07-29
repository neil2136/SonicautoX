"""Phase 8 — Topology Connections module."""
import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.api.v1.deps import get_current_user
from app.models.user import User
from app.models.phase8 import Connection
from app.models.node import Node

router = APIRouter()


@router.post("/connections/")
async def create_connection(
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conn = Connection(
        source_node_id=body["source_node_id"],
        source_interface=body.get("source_interface"),
        target_node_id=body["target_node_id"],
        target_interface=body.get("target_interface"),
        connection_type=body.get("connection_type", "ethernet"),
        bandwidth_mbps=body.get("bandwidth_mbps"),
        metadata_=body.get("metadata"),
    )
    db.add(conn)
    await db.commit()
    await db.refresh(conn)
    return _serialize(conn)


@router.get("/connections/topology-graph")
async def topology_graph(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conns_r = await db.execute(select(Connection))
    conns = conns_r.scalars().all()

    # Collect unique node ids
    node_ids = set()
    for c in conns:
        node_ids.add(c.source_node_id)
        node_ids.add(c.target_node_id)

    # Also include a few nodes even without connections for context
    nodes_r = await db.execute(select(Node).limit(50))
    all_nodes = nodes_r.scalars().all()
    for n in all_nodes:
        node_ids.add(n.id)

    nodes_r2 = await db.execute(select(Node).where(Node.id.in_(list(node_ids))))
    nodes = nodes_r2.scalars().all()

    return {
        "nodes": [
            {"id": n.id, "name": n.name, "type": n.node_type,
             "ip": n.ip_address, "is_active": n.is_active}
            for n in nodes
        ],
        "edges": [_serialize(c) for c in conns],
    }


@router.get("/connections/trace-path")
async def trace_path(
    source_node_id: int,
    target_node_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # BFS path finding
    conns_r = await db.execute(select(Connection))
    conns = conns_r.scalars().all()

    adj: dict[int, list[int]] = {}
    for c in conns:
        adj.setdefault(c.source_node_id, []).append(c.target_node_id)
        adj.setdefault(c.target_node_id, []).append(c.source_node_id)

    from collections import deque
    queue = deque([(source_node_id, [source_node_id])])
    visited = {source_node_id}
    while queue:
        node, path = queue.popleft()
        if node == target_node_id:
            return {"path": path, "hops": len(path) - 1}
        for nb in adj.get(node, []):
            if nb not in visited:
                visited.add(nb)
                queue.append((nb, path + [nb]))
    return {"path": [], "hops": -1, "message": "No path found"}


@router.get("/connections/node/{node_id}")
async def get_node_connections(
    node_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    r = await db.execute(
        select(Connection).where(
            (Connection.source_node_id == node_id) | (Connection.target_node_id == node_id)
        )
    )
    return [_serialize(c) for c in r.scalars().all()]


@router.get("/connections/node/{node_id}/available-interfaces")
async def get_available_interfaces(
    node_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    node = await db.get(Node, node_id)
    if not node:
        raise HTTPException(404, "Node not found")

    used_r = await db.execute(
        select(Connection).where(
            (Connection.source_node_id == node_id) | (Connection.target_node_id == node_id)
        )
    )
    used_conns = used_r.scalars().all()
    used_ifaces = set()
    for c in used_conns:
        if c.source_node_id == node_id and c.source_interface:
            used_ifaces.add(c.source_interface)
        if c.target_node_id == node_id and c.target_interface:
            used_ifaces.add(c.target_interface)

    all_ifaces = []
    if node.interfaces:
        for iface in node.interfaces:
            all_ifaces.append({
                **iface,
                "available": iface.get("name") not in used_ifaces,
            })

    return {"node_id": node_id, "interfaces": all_ifaces}


@router.get("/connections/interface/{node_id}/{interface_name}")
async def get_interface_connection(
    node_id: int,
    interface_name: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    r = await db.execute(
        select(Connection).where(
            ((Connection.source_node_id == node_id) & (Connection.source_interface == interface_name)) |
            ((Connection.target_node_id == node_id) & (Connection.target_interface == interface_name))
        )
    )
    conn = r.scalar_one_or_none()
    if not conn:
        return {"connected": False}
    return {"connected": True, **_serialize(conn)}


@router.get("/connections/interface-stats/{node_id}")
async def get_interface_stats(
    node_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    r = await db.execute(
        select(Connection).where(
            (Connection.source_node_id == node_id) | (Connection.target_node_id == node_id)
        )
    )
    conns = r.scalars().all()
    return {
        "node_id": node_id,
        "total_connections": len(conns),
        "interfaces": [
            {"interface": c.source_interface if c.source_node_id == node_id else c.target_interface,
             "connected_to_node": c.target_node_id if c.source_node_id == node_id else c.source_node_id,
             "bandwidth_mbps": c.bandwidth_mbps}
            for c in conns
        ],
    }


@router.patch("/connections/{conn_id}")
async def update_connection(
    conn_id: int,
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conn = await db.get(Connection, conn_id)
    if not conn:
        raise HTTPException(404, "Connection not found")
    for k, v in body.items():
        if hasattr(conn, k):
            setattr(conn, k, v)
    await db.commit()
    await db.refresh(conn)
    return _serialize(conn)


@router.delete("/connections/{conn_id}", status_code=204)
async def delete_connection(
    conn_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conn = await db.get(Connection, conn_id)
    if not conn:
        raise HTTPException(404, "Connection not found")
    await db.delete(conn)
    await db.commit()


def _serialize(c: Connection) -> dict:
    return {
        "id": c.id,
        "source_node_id": c.source_node_id,
        "source_interface": c.source_interface,
        "target_node_id": c.target_node_id,
        "target_interface": c.target_interface,
        "connection_type": c.connection_type,
        "bandwidth_mbps": c.bandwidth_mbps,
        "metadata": c.metadata_,
        "created_at": c.created_at.isoformat() if c.created_at else None,
    }
