"""GeneratedSuite lifecycle service.

Responsibilities:
  - create suite draft from AI-generated files (stores DB, never touches Worker)
  - static validation (YAML schema + Python AST) — no firewall calls
  - versioned edits + rollback
  - sync to Worker via SSH/SFTP (user-triggered)
  - run pytest on Worker (user-triggered)

Local (backend) NEVER executes tests. The firewall is only contacted from
the Worker container during pytest.
"""
from __future__ import annotations

import ast
import json
import os
import re

import yaml
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.automation import GeneratedSuite, GeneratedSuiteVersion


# ── suite CRUD ─────────────────────────────────────────────────────────

async def create_suite(db: AsyncSession, *, user_id: int, name: str,
                       files: list[dict], manifest: dict | None = None,
                       test_type: str = "api", conversation_id: int | None = None,
                       framework_commit: str | None = None,
                       description: str | None = None) -> GeneratedSuite:
    suite = GeneratedSuite(
        user_id=user_id, conversation_id=conversation_id, name=name,
        description=description, test_type=test_type, files=files,
        manifest=manifest, framework_commit=framework_commit, status="draft",
        current_version=1,
    )
    db.add(suite)
    await db.flush()
    db.add(GeneratedSuiteVersion(
        suite_id=suite.id, version=1, files=files, manifest=manifest,
        created_by=user_id, change_note="initial generation",
    ))
    await db.commit()
    await db.refresh(suite)
    return suite


async def list_user_suites(db: AsyncSession, user_id: int) -> list[GeneratedSuite]:
    r = await db.execute(
        select(GeneratedSuite).where(GeneratedSuite.user_id == user_id)
        .order_by(GeneratedSuite.updated_at.desc())
    )
    return list(r.scalars().all())


async def get_suite(db: AsyncSession, suite_id: int, user_id: int) -> GeneratedSuite | None:
    r = await db.execute(
        select(GeneratedSuite).where(GeneratedSuite.id == suite_id,
                                     GeneratedSuite.user_id == user_id)
    )
    return r.scalar_one_or_none()


async def update_suite_files(db: AsyncSession, suite: GeneratedSuite, *,
                             files: list[dict], manifest: dict | None,
                             change_note: str, user_id: int) -> GeneratedSuite:
    new_version = (suite.current_version or 1) + 1
    suite.files = files
    suite.manifest = manifest
    suite.current_version = new_version
    suite.status = "draft"
    db.add(GeneratedSuiteVersion(
        suite_id=suite.id, version=new_version, files=files, manifest=manifest,
        created_by=user_id, change_note=change_note,
    ))
    await db.commit()
    await db.refresh(suite)
    return suite


async def rollback_suite(db: AsyncSession, suite: GeneratedSuite, *,
                         version: int, user_id: int) -> GeneratedSuite:
    r = await db.execute(
        select(GeneratedSuiteVersion).where(
            GeneratedSuiteVersion.suite_id == suite.id,
            GeneratedSuiteVersion.version == version,
        )
    )
    snap = r.scalar_one_or_none()
    if not snap:
        raise ValueError(f"version {version} not found")
    return await update_suite_files(
        db, suite, files=snap.files, manifest=snap.manifest,
        change_note=f"rollback to v{version}", user_id=user_id,
    )


# ── static validation (local, no firewall) ────────────────────────────

def validate_suite(suite: GeneratedSuite) -> dict:
    """Static-only validation. Returns {valid, errors, warnings}.

    - YAML files: parse + required-field check (id/method/expected_status/marks)
    - Python files: ast.parse for syntax
    - manifest: required keys
    Never makes network calls.
    """
    errors: list[str] = []
    warnings: list[str] = []
    files = suite.files or []

    for f in files:
        name, content = f.get("name", ""), f.get("content", "")
        if name.endswith((".yaml", ".yml")):
            try:
                data = yaml.safe_load(content)
                if not isinstance(data, dict):
                    errors.append(f"{name}: top-level must be a mapping of case_id -> case")
                    continue
                for cid, case in data.items():
                    if not isinstance(case, dict):
                        errors.append(
                            f"{name}/{cid}: each case must be a mapping of fields, "
                            f"got {type(case).__name__}: {str(case)[:80]}"
                        )
                        continue
                    for req in ("method", "expected_status", "marks"):
                        if req not in case:
                            errors.append(f"{name}/{cid}: missing required field '{req}'")
            except yaml.YAMLError as e:
                errors.append(f"{name}: YAML parse error: {e}")
        elif name.endswith(".py"):
            try:
                ast.parse(content)
            except SyntaxError as e:
                errors.append(f"{name}: Python syntax error: {e}")
        elif name == "manifest.json":
            try:
                m = json.loads(content)
                for req in ("module", "framework", "test_file"):
                    if req not in m:
                        errors.append(f"manifest.json: missing '{req}'")
            except json.JSONDecodeError as e:
                errors.append(f"manifest.json: JSON parse error: {e}")

    return {"valid": not errors, "errors": errors, "warnings": warnings}


# ── Worker sync + run (delegated to SSH helpers) ───────────────────────

def _ns(name: str, user_id: int, suite_id: int) -> str:
    """Insert a __u{uid}s{sid} namespace before the file extension."""
    stem, dot, ext = name.rpartition(".")
    return f"{stem}__u{user_id}s{suite_id}.{ext}" if dot else f"{name}__u{user_id}s{suite_id}"


_LOAD_CASES_RE = re.compile(
    r'''load_cases\(\s*(['"])([^'"]+)\1\s*,\s*['"]([^'"]+)['"]\s*\)''',
)


async def sync_to_worker(suite: GeneratedSuite, user_id: int) -> dict:
    """Deploy suite files INTO the worker's test_framework tree (framework mode).

    Why in-tree: the generated wrapper imports tests.api.bin.api_helpers and
    load_cases() resolves YAML via the framework's fixed DATA_DIR — both only
    work when files live inside test_framework/ (same as the legacy pipeline).

    Multi-user isolation: every deployed basename gets a __u{uid}s{sid}
    suffix so parallel users/suites never collide; the wrapper's
    load_cases("<feature>", "<yaml>") call is rewritten to the namespaced
    yaml basename. Re-syncing the same suite overwrites its own files
    (idempotent). manifest.json is not deployed (DB is authoritative).

    Returns {worker_path, file_count, deployed} where worker_path is the
    framework-relative pytest target.
    """
    import asyncssh

    host = os.getenv("WORKER_HOST")
    user = os.getenv("WORKER_SSH_USER", "root")
    pwd = os.getenv("WORKER_SSH_PASS")
    tf = os.getenv("WORKER_TF_PATH", "/home/test/sonicauto/test_framework")
    sid = suite.id

    def _rewrite_py(content: str) -> str:
        # groups: 1=quote, 2=feature (keep as-is), 3=yaml filename (namespace it)
        return _LOAD_CASES_RE.sub(
            lambda m: f'load_cases({m.group(1)}{m.group(2)}{m.group(1)}, '
                      f'"{_ns(m.group(3), user_id, sid)}")',
            content,
        )

    deployed: list[str] = []
    wrapper_rel: str | None = None
    async with asyncssh.connect(
        host, username=user, password=pwd, known_hosts=None, connect_timeout=10
    ) as conn:
        async with conn.start_sftp_client() as sftp:
            for f in (suite.files or []):
                rel = f.get("name") or ""
                if not rel or rel == "manifest.json":
                    continue
                # G2: 路径穿越防护 —— 文件名来自 LLM 输出，拒绝绝对路径与 '..' 段，
                # 否则会越出 test_framework 工作目录（AD-07）。
                norm = rel.replace("\\", "/")
                if norm.startswith("/") or ".." in norm.split("/"):
                    raise ValueError(f"illegal suite file path in suite {sid}: {rel!r}")
                base = rel.rsplit("/", 1)[-1]
                ns_base = _ns(base, user_id, sid)
                rel_dir = rel.rsplit("/", 1)[0] if "/" in rel else ""
                remote = f"{tf}/{rel_dir}/{ns_base}" if rel_dir else f"{tf}/{ns_base}"
                content = f.get("content") or ""
                if rel.endswith(".py"):
                    content = _rewrite_py(content)
                    if wrapper_rel is None:
                        wrapper_rel = f"{rel_dir}/{ns_base}" if rel_dir else ns_base
                await conn.run(f"mkdir -p {tf}/{rel_dir}", check=True)
                async with await sftp.open(remote, "w") as fp:
                    await fp.write(content)
                deployed.append(remote.removeprefix(tf + "/"))

    suite.worker_path = wrapper_rel or (deployed[0] if deployed else None)
    suite.status = "synced"
    return {"worker_path": suite.worker_path, "file_count": len(deployed), "deployed": deployed}


async def run_on_worker(suite: GeneratedSuite) -> dict:
    """Run pytest for the suite inside the worker's test_framework container.

    The suite must be synced first (suite.worker_path = framework-relative
    wrapper path). Runs exactly like the legacy framework_mode flow:
      cd {tf} && python3 -m pytest <wrapper> -v --tb=short
    so conftest.py, pytest.ini and .env all load correctly.
    """
    import asyncssh

    host = os.getenv("WORKER_HOST")
    user = os.getenv("WORKER_SSH_USER", "root")
    pwd = os.getenv("WORKER_SSH_PASS")
    container = os.getenv("WORKER_CONTAINER", "linux-pytest-worker")
    tf = os.getenv("WORKER_TF_PATH", "/home/test/sonicauto/test_framework")

    test_file = suite.worker_path
    if not test_file:
        manifest = suite.manifest or {}
        test_file = manifest.get("test_file")
    if not test_file:
        py = next((f for f in (suite.files or []) if f.get("name", "").endswith(".py")), None)
        test_file = py["name"] if py else "test_generated.py"

    cmd = (
        f"docker exec {container} bash -c "
        f"'cd {tf} && python3 -m pytest {test_file} -v --tb=short 2>&1'"
    )
    async with asyncssh.connect(host, username=user, password=pwd, known_hosts=None) as c:
        res = await c.run(cmd, timeout=1800)
    return {"exit_code": res.exit_status, "stdout": res.stdout, "stderr": res.stderr}
