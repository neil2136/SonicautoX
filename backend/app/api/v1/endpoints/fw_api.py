"""
Firewall API Case Auto-Generation Pipeline
Routes: /api/v1/fw-api/...
Completely independent — does not import any other endpoint module.
"""
import asyncio
import json
import os
import sys
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import decode_token
from app.core.token_blocklist import is_revoked
from app.models.user import User
from app.models.node import Node
from app.models.testbed import Testbed
from app.models.vmhost import VMHost
from app.models.firewall_api import FirewallEndpoint
from app.api.v1.schemas.fw_api import (
    FirewallEndpointCreate,
    FirewallEndpointUpdate,
    FirewallEndpointRead,
    FirewallEndpointBatchItem,
    SyncRequest,
)
from app.api.v1.deps import get_current_active_user

router = APIRouter()

_SCRIPTS_DIR = os.path.join(os.path.dirname(__file__), "../../../../scripts")
_FRAMEWORK_BASE = os.environ.get("TEST_FRAMEWORK_PATH", "/home/test/sonicauto/test_framework")


# ── SSE auth helper ─────────────────────────────────────────────────────────

async def _get_user_from_token(token: str, db: AsyncSession) -> User:
    """Validate a query-param token (used by SSE endpoints where headers aren't available)."""
    from sqlalchemy.orm import selectinload
    payload = decode_token(token)
    if payload is None:
        raise HTTPException(status_code=401, detail="Invalid token")
    username = payload.get("sub")
    jti = payload.get("jti")
    if not username or not jti:
        raise HTTPException(status_code=401, detail="Invalid token payload")
    if await is_revoked(jti):
        raise HTTPException(status_code=401, detail="Token revoked")
    result = await db.execute(
        select(User).where(User.username == username).options(selectinload(User.permissions))
    )
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found or inactive")
    return user


def _sse(obj: dict) -> str:
    return f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"


# ── CRUD ─────────────────────────────────────────────────────────────────────

@router.get("/fw-api/endpoints", response_model=list[FirewallEndpointRead])
async def list_endpoints(
    module: Optional[str] = None,
    platform: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    q = select(FirewallEndpoint).order_by(FirewallEndpoint.module, FirewallEndpoint.method, FirewallEndpoint.endpoint)
    if module:
        q = q.where(FirewallEndpoint.module == module)
    if platform:
        q = q.where(FirewallEndpoint.platform == platform)
    result = await db.execute(q)
    return result.scalars().all()


@router.post("/fw-api/endpoints", response_model=FirewallEndpointRead, status_code=201)
async def create_endpoint(
    body: FirewallEndpointCreate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    ep = FirewallEndpoint(**body.model_dump())
    db.add(ep)
    await db.commit()
    await db.refresh(ep)
    return ep


@router.post("/fw-api/endpoints/batch", response_model=dict)
async def batch_upsert_endpoints(
    items: list[FirewallEndpointBatchItem],
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    """Upsert endpoints by (method, endpoint) unique key."""
    inserted = 0
    updated = 0
    for item in items:
        result = await db.execute(
            select(FirewallEndpoint).where(
                FirewallEndpoint.method == item.method,
                FirewallEndpoint.endpoint == item.endpoint,
            )
        )
        existing = result.scalar_one_or_none()
        if existing:
            for k, v in item.model_dump(exclude_unset=True).items():
                setattr(existing, k, v)
            updated += 1
        else:
            db.add(FirewallEndpoint(**item.model_dump()))
            inserted += 1
    await db.commit()
    return {"inserted": inserted, "updated": updated}


@router.put("/fw-api/endpoints/{ep_id}", response_model=FirewallEndpointRead)
async def update_endpoint(
    ep_id: int,
    body: FirewallEndpointUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(FirewallEndpoint).where(FirewallEndpoint.id == ep_id))
    ep = result.scalar_one_or_none()
    if not ep:
        raise HTTPException(404, "Endpoint not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(ep, k, v)
    await db.commit()
    await db.refresh(ep)
    return ep


@router.delete("/fw-api/endpoints/{ep_id}", status_code=204)
async def delete_endpoint(
    ep_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(FirewallEndpoint).where(FirewallEndpoint.id == ep_id))
    ep = result.scalar_one_or_none()
    if not ep:
        raise HTTPException(404, "Endpoint not found")
    await db.delete(ep)
    await db.commit()


# ── Firewall node / testbed helpers ──────────────────────────────────────────

@router.get("/fw-api/nodes")
async def list_firewall_nodes(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(
        select(Node).where(Node.node_type == "firewall", Node.is_active == True)
        .order_by(Node.name)
    )
    nodes = result.scalars().all()
    return [
        {"id": n.id, "name": n.name, "ip_address": n.ip_address,
         "ssh_username": n.ssh_username, "model": n.model}
        for n in nodes
    ]


@router.get("/fw-api/testbeds")
async def list_testbeds(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(Testbed).order_by(Testbed.name))
    testbeds = result.scalars().all()
    return [{"id": t.id, "name": t.name, "status": t.status} for t in testbeds]


@router.get("/fw-api/testbeds/{testbed_id}/hosts")
async def list_testbed_hosts(
    testbed_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    result = await db.execute(select(Testbed).where(Testbed.id == testbed_id))
    tb = result.scalar_one_or_none()
    if not tb:
        raise HTTPException(404, "Testbed not found")
    # Return vm_hosts linked to this testbed
    return [
        {"id": h.id, "name": h.name, "ip_address": h.ip_address, "status": h.status}
        for h in (tb.vm_hosts or [])
    ]


# ── SSE: capture/stream ───────────────────────────────────────────────────────

@router.get("/fw-api/capture/stream")
async def capture_stream(
    token: str = Query(...),
    node_id: int = Query(...),
    module: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    user = await _get_user_from_token(token, db)

    result = await db.execute(select(Node).where(Node.id == node_id))
    node = result.scalar_one_or_none()
    if not node:
        raise HTTPException(404, "Node not found")

    ip = node.ip_address or ""
    username = node.ssh_username or node.username or ""
    password = node.ssh_password or node.password or ""

    if not ip or not username:
        raise HTTPException(400, "Node missing ip_address or ssh credentials")

    script_path = os.path.join(_SCRIPTS_DIR, "capture_api.py")

    async def _stream():
        yield _sse({"level": "INFO", "msg": f"启动捕获：{node.name} ({ip}) 模块={module}"})
        try:
            proc = await asyncio.create_subprocess_exec(
                sys.executable, script_path,
                "--ip", ip,
                "--username", username,
                "--password", password,
                "--module", module,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
        except Exception as e:
            yield _sse({"level": "ERROR", "msg": f"启动脚本失败: {e}"})
            yield _sse({"level": "DONE"})
            return

        batch_items = []
        keepalive_counter = 0

        async for raw_line in proc.stdout:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except Exception:
                yield _sse({"level": "WARN", "msg": f"非 JSON 输出: {line[:200]}"})
                continue

            yield _sse(obj)

            if obj.get("level") == "DATA":
                ep = obj.get("endpoint", {})
                if ep:
                    batch_items.append(ep)

            keepalive_counter += 1
            if keepalive_counter % 5 == 0:
                yield _sse({"level": "PING"})

            if obj.get("level") == "DONE":
                break

        await proc.wait()

        # Persist captured endpoints via batch upsert
        if batch_items:
            yield _sse({"level": "INFO", "msg": f"写入数据库：{len(batch_items)} 条端点..."})
            async with db as session:
                inserted = 0
                updated = 0
                for item in batch_items:
                    res = await session.execute(
                        select(FirewallEndpoint).where(
                            FirewallEndpoint.method == item["method"],
                            FirewallEndpoint.endpoint == item["endpoint"],
                        )
                    )
                    existing = res.scalar_one_or_none()
                    if existing:
                        for k, v in item.items():
                            if hasattr(existing, k):
                                setattr(existing, k, v)
                        updated += 1
                    else:
                        session.add(FirewallEndpoint(**{
                            k: v for k, v in item.items()
                            if k in ("module", "method", "endpoint", "request_body", "response_body", "status_code", "notes")
                        }))
                        inserted += 1
                await session.commit()
            yield _sse({"level": "INFO", "msg": f"数据库更新：新增 {inserted} 条，更新 {updated} 条"})

        yield _sse({"level": "DONE"})

    return StreamingResponse(_stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


# ── SSE: generate/stream ──────────────────────────────────────────────────────

@router.get("/fw-api/generate/stream")
async def generate_stream(
    token: str = Query(...),
    module: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    user = await _get_user_from_token(token, db)

    result = await db.execute(
        select(FirewallEndpoint)
        .where(FirewallEndpoint.module == module, FirewallEndpoint.is_active == True)
        .order_by(FirewallEndpoint.method, FirewallEndpoint.endpoint)
    )
    endpoints = result.scalars().all()

    if not endpoints:
        async def _empty():
            yield _sse({"level": "WARN", "msg": f"模块 {module} 没有已捕获的端点，请先执行 Capture"})
            yield _sse({"level": "DONE"})
        return StreamingResponse(_empty(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})

    endpoints_data = [
        {"method": e.method, "endpoint": e.endpoint,
         "request_body": e.request_body, "response_body": e.response_body,
         "status_code": e.status_code}
        for e in endpoints
    ]

    # Capture logs and results in a queue so we can stream them
    log_queue: asyncio.Queue = asyncio.Queue()

    # Load KB entries for API module (both + method1) to inject into gen_cases.
    # few_shot entries (category="few_shot") are separated and passed as few_shot= param.
    # All other entries (sonicos_rules / yaml_format / custom) are passed as kb_entries=.
    _kb_entries_raw: list = []
    _few_shot_yaml: str | None = None
    try:
        from app.models.automation import KnowledgeEntry as _KE
        _kb_q = (
            select(_KE)
            .where(_KE.test_module == "api", _KE.is_active == True, _KE.applies_to.in_(["both", "method1"]))
            .order_by(_KE.sort_order)
        )
        _kb_res = await db.execute(_kb_q)
        _all_kb = list(_kb_res.scalars().all())
        _few_shot_entries = [e for e in _all_kb if e.category == "few_shot"]
        _rule_entries = [e for e in _all_kb if e.category != "few_shot"]
        _kb_entries_raw = [{"title": e.title, "content": e.content} for e in _rule_entries]
        if _few_shot_entries:
            _few_shot_yaml = "\n\n".join(e.content for e in _few_shot_entries)
    except Exception:
        pass

    async def _stream():
        yield _sse({"level": "INFO", "msg": f"开始生成 {module} 模块测试用例（{len(endpoints)} 个端点）..."})

        loop = asyncio.get_event_loop()

        def _run_gen():
            # Import gen_cases from scripts dir
            import importlib.util
            spec = importlib.util.spec_from_file_location(
                "gen_cases", os.path.join(_SCRIPTS_DIR, "gen_cases.py")
            )
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)

            def _on_log(level, msg):
                asyncio.run_coroutine_threadsafe(log_queue.put({"level": level, "msg": msg}), loop)

            try:
                yaml_str, warnings = mod.generate_cases(
                    module, endpoints_data, on_log=_on_log,
                    kb_entries=_kb_entries_raw or None,
                    few_shot=_few_shot_yaml,
                )
            except Exception as exc:
                asyncio.run_coroutine_threadsafe(
                    log_queue.put({"level": "__RESULT__", "yaml": "", "warnings": [f"generate_cases 异常: {exc}"]}),
                    loop,
                )
                return
            asyncio.run_coroutine_threadsafe(
                log_queue.put({"level": "__RESULT__", "yaml": yaml_str, "warnings": warnings}),
                loop,
            )

        loop.run_in_executor(None, _run_gen)

        result_data = None
        # Use short inner timeout + keepalive so proxies don't drop the connection.
        # Total limit: 600s (large modules with DeepSeek can take several minutes).
        TOTAL_TIMEOUT = 600
        elapsed = 0
        TICK = 8  # send PING every 8s while waiting
        while elapsed < TOTAL_TIMEOUT:
            try:
                item = await asyncio.wait_for(log_queue.get(), timeout=TICK)
            except asyncio.TimeoutError:
                elapsed += TICK
                yield _sse({"level": "PING"})
                continue

            if item.get("level") == "__RESULT__":
                result_data = item
                break
            yield _sse(item)
            yield _sse({"level": "PING"})

        if result_data is None:
            yield _sse({"level": "ERROR", "msg": f"AI 响应超时（{TOTAL_TIMEOUT}s）"})

        if result_data:
            yaml_str = result_data.get("yaml", "")
            warnings = result_data.get("warnings", [])

            for w in warnings:
                yield _sse({"level": "WARN", "msg": w})

            if yaml_str:
                # Persist yaml draft to DB
                for ep in endpoints:
                    ep.generated_yaml = yaml_str
                async with db:
                    await db.commit()

                yield _sse({"level": "RESULT", "payload": {"yaml": yaml_str, "module": module}})
                yield _sse({"level": "INFO", "msg": "YAML 草稿已保存到数据库"})

        yield _sse({"level": "DONE"})

    return StreamingResponse(_stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


# ── System prompt preview ─────────────────────────────────────────────────────

@router.get("/fw-api/system-prompt-preview")
async def system_prompt_preview(
    token: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    """Return the fully-rendered system prompt that would be sent to the AI on the next Generate Cases run.
    Loads active KB rule entries from DB (category != few_shot), builds the prompt via gen_cases.build_system_prompt(),
    and returns the result as plain text.
    """
    await _get_user_from_token(token, db)

    try:
        from app.models.automation import KnowledgeEntry as _KE
        _kb_q = (
            select(_KE)
            .where(
                _KE.test_module == "api",
                _KE.is_active == True,  # noqa: E712
                _KE.applies_to.in_(["both", "method1"]),
                _KE.category != "few_shot",
            )
            .order_by(_KE.sort_order)
        )
        _kb_res = await db.execute(_kb_q)
        kb_entries = [{"title": e.title, "content": e.content} for e in _kb_res.scalars().all()]
    except Exception:
        kb_entries = []

    import importlib.util
    spec = importlib.util.spec_from_file_location("gen_cases", os.path.join(_SCRIPTS_DIR, "gen_cases.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    prompt = mod.build_system_prompt(kb_entries or None)
    return {"prompt": prompt, "kb_entry_count": len(kb_entries)}


# ── SSE: sync/stream ──────────────────────────────────────────────────────────

@router.post("/fw-api/sync/stream")
async def sync_stream(
    body: SyncRequest,
    token: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    user = await _get_user_from_token(token, db)

    # Resolve yaml content
    yaml_content = body.yaml_content
    if not yaml_content:
        # Use latest generated_yaml from DB for this module
        result = await db.execute(
            select(FirewallEndpoint)
            .where(FirewallEndpoint.module == body.module, FirewallEndpoint.generated_yaml.isnot(None))
            .limit(1)
        )
        ep = result.scalar_one_or_none()
        if ep:
            yaml_content = ep.generated_yaml
    if not yaml_content:
        async def _no_yaml():
            yield _sse({"level": "ERROR", "msg": f"模块 {body.module} 没有可同步的 YAML，请先 Generate"})
            yield _sse({"level": "DONE"})
        return StreamingResponse(_no_yaml(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})

    # Resolve host
    result = await db.execute(select(VMHost).where(VMHost.id == body.host_id))
    host = result.scalar_one_or_none()
    if not host:
        raise HTTPException(404, "VMHost not found")

    host_ip = host.ip or host.lan_address or ""
    ssh_user = host.username or host.init_username or "root"
    ssh_pass = host.password_encrypted or host.init_password or ""

    remote_data_dir = f"{_FRAMEWORK_BASE}/tests/api/data/{body.module}"
    remote_yaml_path = f"{remote_data_dir}/ai_cases.yaml"
    module = body.module
    yaml_to_write = yaml_content

    async def _stream():
        yield _sse({"level": "INFO", "msg": f"连接主机 {host.name} ({host_ip})..."})
        try:
            import paramiko
        except ImportError:
            yield _sse({"level": "ERROR", "msg": "paramiko 未安装"})
            yield _sse({"level": "DONE"})
            return

        try:
            ssh = paramiko.SSHClient()
            ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            ssh.connect(host_ip, username=ssh_user, password=ssh_pass, timeout=15)
        except Exception as e:
            yield _sse({"level": "ERROR", "msg": f"SSH 连接失败: {e}"})
            yield _sse({"level": "DONE"})
            return

        try:
            import yaml as _yaml

            # Ensure remote directory exists
            _, _, _ = ssh.exec_command(f"mkdir -p {remote_data_dir}")

            # Read existing ai_cases.yaml (if any) for incremental merge
            stdin, stdout, stderr = ssh.exec_command(f"cat {remote_yaml_path} 2>/dev/null")
            existing_raw = stdout.read().decode("utf-8", errors="replace")

            existing_cases = {}
            if existing_raw.strip():
                try:
                    existing_cases = _yaml.safe_load(existing_raw) or {}
                except Exception as e:
                    yield _sse({"level": "WARN", "msg": f"远程 YAML 解析失败，将覆盖写入: {e}"})

            # Parse new cases
            try:
                new_cases = _yaml.safe_load(yaml_to_write) or {}
            except Exception as e:
                yield _sse({"level": "ERROR", "msg": f"本地 YAML 解析失败: {e}"})
                ssh.close()
                yield _sse({"level": "DONE"})
                return

            added = 0
            skipped = 0
            merged = {**existing_cases}
            for case_id, case_data in new_cases.items():
                if case_id in existing_cases:
                    yield _sse({"level": "INFO", "msg": f"跳过（已存在）: {case_id}"})
                    skipped += 1
                else:
                    merged[case_id] = case_data
                    yield _sse({"level": "INFO", "msg": f"新增: {case_id}"})
                    added += 1

            # Write merged YAML back
            merged_yaml = _yaml.dump(merged, allow_unicode=True, default_flow_style=False, sort_keys=False)
            sftp = ssh.open_sftp()
            with sftp.open(remote_yaml_path, "w") as f:
                f.write(merged_yaml)

            # Auto-generate test_{module}_ai.py wrapper if it doesn't exist
            remote_test_dir = f"{_FRAMEWORK_BASE}/tests/api/{module}"
            remote_test_path = f"{remote_test_dir}/test_{module}_ai.py"
            _, stdout_check, _ = ssh.exec_command(f"test -f {remote_test_path} && echo EXISTS || echo MISSING")
            file_status = stdout_check.read().decode().strip()
            if file_status == "MISSING":
                pascal = "".join(w.capitalize() for w in module.replace("-", "_").split("_"))
                wrapper = f'''import pytest
from tests.api.bin.api_helpers import CRUDBaseTest, load_cases

pytestmark = [
    pytest.mark.api,
    pytest.mark.{module},
    pytest.mark.xdist_group("{module}"),
]


class Test{pascal}(CRUDBaseTest):
    @pytest.mark.parametrize("case", load_cases("{module}", "ai_cases.yaml"))
    def test_case(self, case: dict, fw, teardown_registry) -> None:
        self.execute_case(getattr(fw, "{module}"), case, teardown_registry)
'''
                ssh.exec_command(f"mkdir -p {remote_test_dir}")
                import time; time.sleep(0.2)
                with sftp.open(remote_test_path, "w") as f:
                    f.write(wrapper)
                yield _sse({"level": "INFO", "msg": f"生成主执行文件 → {remote_test_path}"})
            else:
                yield _sse({"level": "INFO", "msg": f"主执行文件已存在，跳过生成: {remote_test_path}"})

            sftp.close()

            yield _sse({
                "level": "RESULT",
                "payload": {
                    "added": added, "skipped": skipped,
                    "total": added + skipped,
                    "path": remote_yaml_path,
                }
            })
            yield _sse({"level": "INFO", "msg": f"同步完成：新增 {added} 条，跳过 {skipped} 条 → {remote_yaml_path}"})

        except Exception as e:
            yield _sse({"level": "ERROR", "msg": f"同步失败: {e}"})
        finally:
            ssh.close()

        yield _sse({"level": "DONE"})

    return StreamingResponse(_stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})
