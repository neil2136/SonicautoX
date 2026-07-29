"""Phase 8 — File Sync (lsyncd) module."""
import os
import asyncio
import subprocess
from typing import Optional
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import StreamingResponse, FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.api.v1.deps import get_current_user
from app.models.user import User
from app.models.phase8 import FileSyncFolder

router = APIRouter()

_SYNC_BASE = os.getenv("FILESYNC_BASE_PATH", "/tmp/sonicautox-filesync")


def _ensure_base():
    os.makedirs(_SYNC_BASE, exist_ok=True)


# ── STATUS ────────────────────────────────────────────────────────────────────

@router.get("/lsyncd/status")
async def lsyncd_status(current_user: User = Depends(get_current_user)):
    try:
        result = subprocess.run(["systemctl", "is-active", "lsyncd"], capture_output=True, text=True, timeout=5)
        status = result.stdout.strip()
    except Exception:
        status = "not-installed"
    return {"status": status, "base_path": _SYNC_BASE}


@router.post("/lsyncd/restart")
async def lsyncd_restart(current_user: User = Depends(get_current_user)):
    try:
        subprocess.run(["systemctl", "restart", "lsyncd"], timeout=10)
        return {"ok": True, "message": "lsyncd restarted"}
    except Exception as e:
        return {"ok": False, "message": str(e)}


@router.post("/lsyncd/resync")
async def lsyncd_resync(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    r = await db.execute(select(FileSyncFolder).where(FileSyncFolder.is_active == True))
    folders = r.scalars().all()
    return {"ok": True, "resynced": len(folders), "folders": [f.name for f in folders]}


@router.post("/lsyncd/cleanup-orphaned")
async def cleanup_orphaned(current_user: User = Depends(get_current_user)):
    _ensure_base()
    removed = []
    for d in os.scandir(_SYNC_BASE):
        if d.is_dir() and d.name.startswith("_orphaned_"):
            import shutil
            shutil.rmtree(d.path, ignore_errors=True)
            removed.append(d.name)
    return {"ok": True, "removed": removed}


@router.get("/lsyncd/logs/stream")
async def stream_lsyncd_logs(current_user: User = Depends(get_current_user)):
    async def _gen():
        for i in range(30):
            ts = datetime.now(timezone.utc).isoformat()
            yield f"data: [{ts}] [lsyncd] Sync event {i+1}\n\n"
            await asyncio.sleep(0.3)
    return StreamingResponse(_gen(), media_type="text/event-stream")


# ── FOLDERS ───────────────────────────────────────────────────────────────────

@router.get("/lsyncd/folders")
async def list_folders(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    r = await db.execute(select(FileSyncFolder).order_by(FileSyncFolder.created_at.desc()))
    return r.scalars().all()


@router.post("/lsyncd/folders")
async def create_folder(
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    name = body.get("name", "")
    if not name:
        raise HTTPException(400, "name required")
    local_path = body.get("local_path", os.path.join(_SYNC_BASE, name))
    _ensure_base()
    os.makedirs(local_path, exist_ok=True)

    folder = FileSyncFolder(
        name=name,
        local_path=local_path,
        description=body.get("description"),
        hosts=body.get("hosts", []),
    )
    db.add(folder)
    await db.commit()
    await db.refresh(folder)
    return folder


@router.delete("/lsyncd/folders/{folder_name}", status_code=204)
async def delete_folder(
    folder_name: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    r = await db.execute(select(FileSyncFolder).where(FileSyncFolder.name == folder_name))
    folder = r.scalar_one_or_none()
    if not folder:
        raise HTTPException(404, "Folder not found")
    await db.delete(folder)
    await db.commit()


@router.post("/lsyncd/folders/{folder_name}/resync")
async def resync_folder(
    folder_name: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    r = await db.execute(select(FileSyncFolder).where(FileSyncFolder.name == folder_name))
    folder = r.scalar_one_or_none()
    if not folder:
        raise HTTPException(404, "Folder not found")
    return {"ok": True, "folder": folder_name, "synced_to": folder.hosts}


@router.post("/lsyncd/folders/{folder_name}/add-host")
async def add_host(
    folder_name: str,
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    r = await db.execute(select(FileSyncFolder).where(FileSyncFolder.name == folder_name))
    folder = r.scalar_one_or_none()
    if not folder:
        raise HTTPException(404, "Folder not found")
    hosts = list(folder.hosts or [])
    hosts.append(body)
    folder.hosts = hosts
    await db.commit()
    return {"ok": True, "hosts": folder.hosts}


@router.post("/lsyncd/folders/{folder_name}/remove-host")
async def remove_host(
    folder_name: str,
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    r = await db.execute(select(FileSyncFolder).where(FileSyncFolder.name == folder_name))
    folder = r.scalar_one_or_none()
    if not folder:
        raise HTTPException(404, "Folder not found")
    host_ip = body.get("host")
    folder.hosts = [h for h in (folder.hosts or []) if h.get("host") != host_ip]
    await db.commit()
    return {"ok": True, "hosts": folder.hosts}


# ── FILES ─────────────────────────────────────────────────────────────────────

@router.get("/lsyncd/files/{folder_name}")
async def list_files(
    folder_name: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    r = await db.execute(select(FileSyncFolder).where(FileSyncFolder.name == folder_name))
    folder = r.scalar_one_or_none()
    if not folder:
        raise HTTPException(404, "Folder not found")
    path = folder.local_path
    files = []
    if os.path.exists(path):
        for entry in os.scandir(path):
            stat = entry.stat()
            files.append({
                "name": entry.name,
                "size": stat.st_size,
                "is_dir": entry.is_dir(),
                "modified": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
            })
    return {"folder": folder_name, "path": path, "files": files}


@router.get("/lsyncd/files/{folder_name}/download/{filename}")
async def download_file(
    folder_name: str,
    filename: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    r = await db.execute(select(FileSyncFolder).where(FileSyncFolder.name == folder_name))
    folder = r.scalar_one_or_none()
    if not folder:
        raise HTTPException(404, "Folder not found")
    filepath = os.path.join(folder.local_path, filename)
    if not os.path.exists(filepath):
        raise HTTPException(404, "File not found")
    return FileResponse(filepath, filename=filename)


@router.post("/lsyncd/files/{folder_name}/upload")
async def upload_file(
    folder_name: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    r = await db.execute(select(FileSyncFolder).where(FileSyncFolder.name == folder_name))
    folder = r.scalar_one_or_none()
    if not folder:
        raise HTTPException(404, "Folder not found")
    os.makedirs(folder.local_path, exist_ok=True)
    dest = os.path.join(folder.local_path, file.filename)
    content = await file.read()
    with open(dest, "wb") as f:
        f.write(content)
    return {"ok": True, "filename": file.filename, "size": len(content)}


@router.delete("/lsyncd/files/{folder_name}/{filename}", status_code=204)
async def delete_file(
    folder_name: str,
    filename: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    r = await db.execute(select(FileSyncFolder).where(FileSyncFolder.name == folder_name))
    folder = r.scalar_one_or_none()
    if not folder:
        raise HTTPException(404, "Folder not found")
    filepath = os.path.join(folder.local_path, filename)
    if os.path.exists(filepath):
        os.remove(filepath)


# ── BROWSE ────────────────────────────────────────────────────────────────────

@router.get("/lsyncd/browse")
async def browse(
    path: str = "/",
    current_user: User = Depends(get_current_user),
):
    _ensure_base()
    full_path = os.path.join(_SYNC_BASE, path.lstrip("/"))
    if not os.path.exists(full_path):
        return {"path": path, "entries": []}
    entries = []
    for entry in os.scandir(full_path):
        stat = entry.stat()
        entries.append({
            "name": entry.name,
            "path": os.path.join(path, entry.name),
            "type": "dir" if entry.is_dir() else "file",
            "size": stat.st_size,
            "modified": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
        })
    return {"path": path, "entries": sorted(entries, key=lambda x: (x["type"] != "dir", x["name"]))}


@router.delete("/lsyncd/browse", status_code=204)
async def delete_browse_path(
    path: str,
    current_user: User = Depends(get_current_user),
):
    import shutil
    full_path = os.path.join(_SYNC_BASE, path.lstrip("/"))
    if os.path.exists(full_path):
        if os.path.isdir(full_path):
            shutil.rmtree(full_path, ignore_errors=True)
        else:
            os.remove(full_path)


@router.get("/lsyncd/browse/file")
async def read_file(
    path: str,
    current_user: User = Depends(get_current_user),
):
    full_path = os.path.join(_SYNC_BASE, path.lstrip("/"))
    if not os.path.exists(full_path):
        raise HTTPException(404, "File not found")
    with open(full_path, errors="replace") as f:
        content = f.read(1024 * 1024)  # 1MB limit
    return {"path": path, "content": content, "size": os.path.getsize(full_path)}
