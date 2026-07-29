import json
import httpx
import asyncssh
from typing import Optional
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.models.vmhost import VMHost
from app.models.user import User
from app.api.v1.schemas.container import DeployRequest, RunCommandRequest
from app.api.v1.deps import get_current_active_user
from app.core.config import settings

router = APIRouter()


async def _ssh_run(host: VMHost, cmd: str) -> dict:
    """Run a command on VMHost via SSH. Returns {stdout, stderr, exit_code}."""
    try:
        async with asyncssh.connect(
            host.ip,
            username=host.username or host.init_username,
            password=host.password_encrypted or host.init_password,
            known_hosts=None,
            connect_timeout=settings.SSH_CONNECT_TIMEOUT,
        ) as conn:
            result = await conn.run(cmd, timeout=30)
            return {
                "stdout": result.stdout,
                "stderr": result.stderr,
                "exit_code": result.exit_status,
            }
    except Exception as e:
        return {"stdout": "", "stderr": str(e), "exit_code": -1, "error": str(e)}


async def get_host_or_404(host_id: int, db: AsyncSession) -> VMHost:
    result = await db.execute(select(VMHost).where(VMHost.id == host_id))
    host = result.scalar_one_or_none()
    if not host:
        raise HTTPException(status_code=404, detail="VMHost not found")
    return host


def parse_docker_json_lines(output: str) -> list:
    """Parse newline-separated JSON (docker --format '{{json .}}' output)."""
    items = []
    for line in output.strip().splitlines():
        line = line.strip()
        if line:
            try:
                items.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return items


# Global Docker search (no host_id needed) - must be before /{host_id} routes
@router.get("/vmhosts/docker/search")
async def docker_search(
    q: str = Query(..., description="Search query"),
    current_user: User = Depends(get_current_active_user),
):
    """Search DockerHub for images."""
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                "https://hub.docker.com/v2/search/repositories/",
                params={"query": q, "page_size": 10},
                timeout=10,
            )
            data = resp.json()
            results = data.get("results", [])
            return [
                {
                    "repo_name": r.get("repo_name"),
                    "short_description": r.get("short_description"),
                    "star_count": r.get("star_count"),
                    "pull_count": r.get("pull_count"),
                }
                for r in results
            ]
    except Exception:
        return []


@router.get("/vmhosts/{host_id}/docker/containers")
async def list_containers(
    host_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    host = await get_host_or_404(host_id, db)
    res = await _ssh_run(host, "docker ps -a --format '{{json .}}'")
    if "error" in res:
        return {"error": res["error"], "containers": []}
    containers = parse_docker_json_lines(res["stdout"])
    return containers


@router.get("/vmhosts/{host_id}/docker/containers/{cid}/logs")
async def container_logs(
    host_id: int,
    cid: str,
    tail: int = Query(100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    host = await get_host_or_404(host_id, db)
    res = await _ssh_run(host, f"docker logs --tail={tail} {cid}")
    return {"logs": res["stdout"]}


@router.post("/vmhosts/{host_id}/docker/containers/{cid}/start")
async def start_container(
    host_id: int,
    cid: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    host = await get_host_or_404(host_id, db)
    res = await _ssh_run(host, f"docker start {cid}")
    return {"status": "started", "output": res["stdout"]}


@router.post("/vmhosts/{host_id}/docker/containers/{cid}/stop")
async def stop_container(
    host_id: int,
    cid: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    host = await get_host_or_404(host_id, db)
    res = await _ssh_run(host, f"docker stop {cid}")
    return {"status": "stopped", "output": res["stdout"]}


@router.delete("/vmhosts/{host_id}/docker/containers/{cid}", status_code=204)
async def remove_container(
    host_id: int,
    cid: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    host = await get_host_or_404(host_id, db)
    await _ssh_run(host, f"docker rm -f {cid}")


@router.get("/vmhosts/{host_id}/docker/images")
async def list_images(
    host_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    host = await get_host_or_404(host_id, db)
    res = await _ssh_run(host, "docker images --format '{{json .}}'")
    if "error" in res:
        return {"error": res["error"], "images": []}
    images = parse_docker_json_lines(res["stdout"])
    return images


class RemoveImageRequest(BaseModel):
    image: str


@router.delete("/vmhosts/{host_id}/docker/images")
async def remove_image(
    host_id: int,
    body: RemoveImageRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    host = await get_host_or_404(host_id, db)
    res = await _ssh_run(host, f"docker rmi {body.image}")
    return {"status": "removed", "output": res["stdout"]}


@router.post("/vmhosts/{host_id}/docker/images/run")
async def run_container(
    host_id: int,
    body: DeployRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    host = await get_host_or_404(host_id, db)
    parts = ["docker run"]
    if body.detach:
        parts.append("-d")
    if body.ports:
        for p in body.ports:
            parts.append(f"-p {p}")
    if body.env:
        for k, v in body.env.items():
            parts.append(f"-e {k}={v}")
    if body.volumes:
        for vol in body.volumes:
            parts.append(f"-v {vol}")
    if body.name:
        parts.append(f"--name {body.name}")
    parts.append(body.image)
    if body.command:
        parts.append(body.command)
    cmd = " ".join(parts)
    res = await _ssh_run(host, cmd)
    return {"container_id": res["stdout"].strip(), "command": cmd}


@router.post("/vmhosts/{host_id}/docker/images/run-command")
async def run_docker_command(
    host_id: int,
    body: RunCommandRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    if not body.command.startswith("docker "):
        raise HTTPException(status_code=400, detail="Command must start with 'docker '")
    host = await get_host_or_404(host_id, db)
    res = await _ssh_run(host, body.command)
    return res


@router.get("/vmhosts/{host_id}/docker/networks")
async def list_networks(
    host_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    host = await get_host_or_404(host_id, db)
    res = await _ssh_run(host, "docker network ls --format '{{json .}}'")
    if "error" in res:
        return {"error": res["error"], "networks": []}
    networks = parse_docker_json_lines(res["stdout"])
    return networks


class CreateNetworkRequest(BaseModel):
    name: str
    driver: Optional[str] = None


@router.post("/vmhosts/{host_id}/docker/networks")
async def create_network(
    host_id: int,
    body: CreateNetworkRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    host = await get_host_or_404(host_id, db)
    cmd = "docker network create"
    if body.driver:
        cmd += f" --driver {body.driver}"
    cmd += f" {body.name}"
    await _ssh_run(host, cmd)
    return {"status": "created", "name": body.name}


@router.delete("/vmhosts/{host_id}/docker/networks/{network_name}", status_code=204)
async def remove_network(
    host_id: int,
    network_name: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    host = await get_host_or_404(host_id, db)
    await _ssh_run(host, f"docker network rm {network_name}")


@router.get("/vmhosts/{host_id}/docker/swarm/status")
async def swarm_status(
    host_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    host = await get_host_or_404(host_id, db)
    res = await _ssh_run(host, "docker info --format '{{json .Swarm}}'")
    if "error" in res:
        return {"error": res["error"]}
    try:
        return json.loads(res["stdout"].strip())
    except json.JSONDecodeError:
        return {"raw": res["stdout"]}
