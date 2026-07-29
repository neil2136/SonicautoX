"""Phase 8 — Git Repository management module."""
import os
import subprocess
from typing import Optional
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.api.v1.deps import get_current_user
from app.models.user import User
from app.models.phase8 import GitRepository

router = APIRouter()


def _git(path: str, cmd: str, timeout: int = 30) -> dict:
    os.makedirs(path, exist_ok=True)
    result = subprocess.run(
        cmd, shell=True, cwd=path, capture_output=True, text=True, timeout=timeout
    )
    return {"stdout": result.stdout.strip(), "stderr": result.stderr.strip(), "exit_code": result.returncode}


# ── CRUD ──────────────────────────────────────────────────────────────────────

@router.get("/git/repositories")
async def list_repos(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    r = await db.execute(select(GitRepository).order_by(GitRepository.created_at.desc()))
    return r.scalars().all()


@router.post("/git/repositories")
async def create_repo(
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    local_path = body.get("local_path", f"/tmp/sonicautox-git/{body.get('name', 'repo')}")
    repo = GitRepository(
        name=body.get("name", "repo"),
        local_path=local_path,
        remote_url=body.get("remote_url"),
        branch=body.get("branch", "main"),
        username=body.get("username"),
        token=body.get("token"),
        auto_pull=body.get("auto_pull", False),
    )
    db.add(repo)
    await db.commit()
    await db.refresh(repo)
    # Init local dir
    os.makedirs(local_path, exist_ok=True)
    _git(local_path, "git init")
    _git(local_path, "git config user.email 'sonicautox@local'")
    _git(local_path, "git config user.name 'SonicAutoX'")
    return repo


@router.get("/git/repositories/{repo_id}")
async def get_repo(
    repo_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = await db.get(GitRepository, repo_id)
    if not repo:
        raise HTTPException(404, "Repository not found")
    return repo


@router.patch("/git/repositories/{repo_id}")
async def update_repo(
    repo_id: int,
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = await db.get(GitRepository, repo_id)
    if not repo:
        raise HTTPException(404, "Repository not found")
    for k, v in body.items():
        if hasattr(repo, k):
            setattr(repo, k, v)
    await db.commit()
    await db.refresh(repo)
    return repo


@router.delete("/git/repositories/{repo_id}", status_code=204)
async def delete_repo(
    repo_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = await db.get(GitRepository, repo_id)
    if not repo:
        raise HTTPException(404, "Repository not found")
    await db.delete(repo)
    await db.commit()


# ── GIT OPERATIONS ────────────────────────────────────────────────────────────

@router.get("/git/repositories/{repo_id}/status")
async def git_status(
    repo_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = await db.get(GitRepository, repo_id)
    if not repo:
        raise HTTPException(404, "Repository not found")
    status = _git(repo.local_path, "git status --porcelain")
    branch = _git(repo.local_path, "git branch --show-current")
    log = _git(repo.local_path, "git log --oneline -5")
    return {
        "repo_id": repo_id,
        "path": repo.local_path,
        "branch": branch["stdout"],
        "status": status["stdout"],
        "recent_commits": log["stdout"].splitlines(),
        "is_dirty": bool(status["stdout"]),
    }


@router.get("/git/repositories/{repo_id}/log")
async def git_log(
    repo_id: int,
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = await db.get(GitRepository, repo_id)
    if not repo:
        raise HTTPException(404, "Repository not found")
    r = _git(repo.local_path, f"git log --oneline -{limit}")
    return {"commits": r["stdout"].splitlines(), "repo_id": repo_id}


@router.get("/git/repositories/{repo_id}/tree")
async def git_tree(
    repo_id: int,
    path: str = ".",
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = await db.get(GitRepository, repo_id)
    if not repo:
        raise HTTPException(404, "Repository not found")
    full_path = os.path.join(repo.local_path, path.lstrip("/"))
    entries = []
    if os.path.exists(full_path):
        for entry in os.scandir(full_path):
            if entry.name == ".git":
                continue
            entries.append({
                "name": entry.name,
                "type": "dir" if entry.is_dir() else "file",
                "path": os.path.join(path, entry.name),
            })
    return {"path": path, "entries": entries}


@router.get("/git/repositories/{repo_id}/file")
async def git_file(
    repo_id: int,
    path: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = await db.get(GitRepository, repo_id)
    if not repo:
        raise HTTPException(404, "Repository not found")
    full_path = os.path.join(repo.local_path, path.lstrip("/"))
    if not os.path.exists(full_path):
        raise HTTPException(404, "File not found")
    with open(full_path, errors="replace") as f:
        content = f.read()
    return {"path": path, "content": content}


@router.post("/git/repositories/{repo_id}/commit")
async def git_commit(
    repo_id: int,
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = await db.get(GitRepository, repo_id)
    if not repo:
        raise HTTPException(404, "Repository not found")
    message = body.get("message", "Auto-commit by SonicAutoX")
    r = _git(repo.local_path, f'git add -A && git commit -m "{message}"')
    return r


@router.post("/git/repositories/{repo_id}/pull")
async def git_pull(
    repo_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = await db.get(GitRepository, repo_id)
    if not repo:
        raise HTTPException(404, "Repository not found")
    r = _git(repo.local_path, "git pull", timeout=60)
    repo.last_sync_at = datetime.now(timezone.utc)
    await db.commit()
    return r


@router.post("/git/repositories/{repo_id}/push")
async def git_push(
    repo_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = await db.get(GitRepository, repo_id)
    if not repo:
        raise HTTPException(404, "Repository not found")
    r = _git(repo.local_path, f"git push origin {repo.branch or 'main'}", timeout=60)
    return r


@router.post("/git/repositories/{repo_id}/set-remote")
async def set_remote(
    repo_id: int,
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = await db.get(GitRepository, repo_id)
    if not repo:
        raise HTTPException(404, "Repository not found")
    url = body.get("url", "")
    repo.remote_url = url
    await db.commit()
    r = _git(repo.local_path, f"git remote set-url origin {url} || git remote add origin {url}")
    return r
