import asyncio
import asyncssh
import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.config import settings
from app.models.node import Node
from app.models.vmhost import VMHost

router = APIRouter()
logger = logging.getLogger(__name__)


async def _ssh_shell(
    ws: WebSocket,
    host: str,
    port: int,
    username: str,
    password: str,
    cols: int = 220,
    rows: int = 50,
):
    """Bridge a WebSocket to an SSH interactive shell using raw channel."""
    try:
        conn = await asyncssh.connect(
            host,
            port=port,
            username=username,
            password=password,
            known_hosts=None,
            connect_timeout=settings.SSH_CONNECT_TIMEOUT,
        )
    except asyncssh.PermissionDenied as e:
        logger.warning("SSH auth failed %s@%s: %s", username, host, e)
        await ws.send_text(f"\r\n\x1b[31mAuthentication failed: {e}\x1b[0m\r\n")
        return
    except Exception as e:
        logger.error("SSH connect failed %s: %s", host, e)
        await ws.send_text(f"\r\n\x1b[31mConnection error: {e}\x1b[0m\r\n")
        return

    try:
        stdin, stdout, _ = await conn.open_session(
            request_pty=True,
            term_type="xterm-256color",
            term_size=(cols, rows),
            encoding=None,
        )
    except Exception as e:
        logger.error("SSH session failed %s: %s", host, e)
        await ws.send_text(f"\r\n\x1b[31mSession error: {e}\x1b[0m\r\n")
        conn.close()
        return

    chan = stdin.channel

    async def ws_to_ssh():
        try:
            while True:
                msg = await ws.receive_text()
                if msg.startswith("\x01"):
                    try:
                        parts = msg[1:].split(",")
                        new_cols, new_rows = int(parts[0]), int(parts[1])
                        chan.change_terminal_size(new_cols, new_rows)
                    except Exception:
                        pass
                else:
                    stdin.write(msg.encode("utf-8"))
        except WebSocketDisconnect:
            pass
        except Exception as e:
            logger.debug("ws_to_ssh ended: %s", e)
        finally:
            stdin.write_eof()

    async def ssh_to_ws():
        try:
            while True:
                data = await stdout.read(4096)
                if not data:
                    break
                if isinstance(data, bytes):
                    await ws.send_text(data.decode("utf-8", errors="replace"))
                else:
                    await ws.send_text(str(data))
        except Exception as e:
            logger.debug("ssh_to_ws ended: %s", e)

    try:
        await asyncio.gather(ws_to_ssh(), ssh_to_ws())
    finally:
        conn.close()


@router.websocket("/ws/ssh/node/{node_id}")
async def ssh_node(
    node_id: int,
    websocket: WebSocket,
    cols: int = Query(220),
    rows: int = Query(50),
    token: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    from app.core.security import decode_token
    payload = decode_token(token)
    if not payload:
        await websocket.accept()
        await websocket.send_text("\r\n\x1b[31mUnauthorized\x1b[0m\r\n")
        await websocket.close()
        return

    result = await db.execute(select(Node).where(Node.id == node_id))
    node = result.scalar_one_or_none()
    if not node or not node.ip_address:
        await websocket.accept()
        await websocket.send_text("\r\n\x1b[31mNode not found or no IP\x1b[0m\r\n")
        await websocket.close()
        return

    await websocket.accept()
    await _ssh_shell(
        websocket,
        host=node.ip_address,
        port=node.port or 22,
        username=node.ssh_username or node.username or "",
        password=node.ssh_password or node.password or "",
        cols=cols,
        rows=rows,
    )


@router.websocket("/ws/ssh/vmhost/{host_id}")
async def ssh_vmhost(
    host_id: int,
    websocket: WebSocket,
    cols: int = Query(220),
    rows: int = Query(50),
    token: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    from app.core.security import decode_token
    payload = decode_token(token)
    if not payload:
        await websocket.accept()
        await websocket.send_text("\r\n\x1b[31mUnauthorized\x1b[0m\r\n")
        await websocket.close()
        return

    result = await db.execute(select(VMHost).where(VMHost.id == host_id))
    host = result.scalar_one_or_none()
    if not host or not host.ip:
        await websocket.accept()
        await websocket.send_text("\r\n\x1b[31mHost not found or no IP\x1b[0m\r\n")
        await websocket.close()
        return

    await websocket.accept()
    await _ssh_shell(
        websocket,
        host=host.ip,
        port=22,
        username=host.username or host.init_username or "",
        password=host.password_encrypted or host.init_password or "",
        cols=cols,
        rows=rows,
    )
