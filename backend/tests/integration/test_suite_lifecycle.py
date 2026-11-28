"""L2 集成 · IT-12 / IT-13：套件生命周期（真实 PG + 清理）与多用户隔离（FakeSSH）

DB 策略：复用 dev Postgres（容器内 DATABASE_URL 可用），测试数据用后显式删除，
名字带 it_ 前缀便于识别残留。
"""
from __future__ import annotations

import asyncio
import sys
import types

import pytest
from sqlalchemy import delete, select

from app.models.automation import GeneratedSuite, GeneratedSuiteVersion
from app.services import suite_service
from tests.conftest import make_suite_files
from tests.fakes.ssh import FakeSSH

TF = "/home/test/sonicauto/test_framework"


async def _cleanup_suite(db, suite_id: int):
    await db.execute(delete(GeneratedSuiteVersion).where(
        GeneratedSuiteVersion.suite_id == suite_id))
    await db.execute(delete(GeneratedSuite).where(GeneratedSuite.id == suite_id))
    await db.commit()


async def _any_user_id(db) -> int:
    from app.models.user import User
    uid = (await db.execute(select(User.id).limit(1))).scalar_one_or_none()
    if uid is None:
        pytest.skip("dev 库无用户，无法跑生命周期集成测试")
    return uid


# ── IT-12 done 后 create_suite 落库为 draft，Worker 端无文件 ─────────────
async def test_it12_create_suite_persists_draft_with_version(db):
    uid = await _any_user_id(db)
    files = make_suite_files()
    suite = await suite_service.create_suite(
        db, user_id=uid, name="it12_suite", files=files,
        manifest={"module": "interfaces", "framework": True,
                  "test_file": "test_interfaces_generated.py"},
        test_type="api", framework_commit="abc123",
        description="IT-12 生命周期验证",
    )
    try:
        assert suite.id is not None
        assert suite.status == "draft", "生成后必须为 draft，不得自动同步 Worker"
        assert suite.current_version == 1
        assert suite.worker_path is None, "draft 阶段不得有 Worker 路径"

        v = (await db.execute(select(GeneratedSuiteVersion).where(
            GeneratedSuiteVersion.suite_id == suite.id))).scalars().all()
        assert len(v) == 1 and v[0].version == 1
        assert v[0].files == files

        # 静态校验联动：合规套件 valid=True
        result = suite_service.validate_suite(suite)
        assert result["valid"] is True, result["errors"]
    finally:
        await _cleanup_suite(db, suite.id)


async def test_it12_rollback_restores_previous_files(db):
    """编辑产生 v2 后回滚 v1：文件内容恢复且版本号前进（E2E-07 的 L2 前哨）。"""
    uid = await _any_user_id(db)
    files_v1 = make_suite_files()
    suite = await suite_service.create_suite(
        db, user_id=uid, name="it12_rollback", files=files_v1,
        manifest=None, test_type="api",
    )
    try:
        files_v2 = make_suite_files(wrapper="import pytest\n# v2 change\n")
        await suite_service.update_suite_files(
            db, suite, files=files_v2, manifest=None,
            change_note="edit", user_id=uid)
        assert suite.current_version == 2
        assert suite.status == "draft", "编辑后必须回到 draft，需重新同步"

        rolled = await suite_service.rollback_suite(db, suite, version=1, user_id=uid)
        assert rolled.current_version == 3, "回滚是新版本而非指针回拨"
        assert rolled.files == files_v1, "回滚后内容必须等于 v1"
    finally:
        await _cleanup_suite(db, suite.id)


# ── IT-13 两用户并发 sync：命名空间互不污染（FakeSSH 共享 fs） ────────────
def _fake_suite(sid: int, files: list[dict]):
    return types.SimpleNamespace(
        id=sid, user_id=None, files=files, manifest=None,
        worker_path=None, status="draft",
    )


async def test_it13_concurrent_sync_namespaces_isolated(monkeypatch):
    fake = FakeSSH()
    monkeypatch.setitem(sys.modules, "asyncssh", fake.as_module())
    monkeypatch.setenv("WORKER_HOST", "fake-worker")
    monkeypatch.setenv("WORKER_TF_PATH", TF)

    suite_a = _fake_suite(101, make_suite_files())
    suite_b = _fake_suite(202, make_suite_files())

    await asyncio.gather(
        suite_service.sync_to_worker(suite_a, user_id=1),
        suite_service.sync_to_worker(suite_b, user_id=2),
    )

    paths_a = {p for p in fake.fs if "__u1s101" in p}
    paths_b = {p for p in fake.fs if "__u2s202" in p}
    assert paths_a and paths_b, f"双方文件都应落盘：{list(fake.fs)}"
    assert not (paths_a & paths_b), "两用户路径不得重叠"

    # 同 basename 不互相覆盖：内容分别完整
    yaml_a = next(p for p in paths_a if p.endswith(".yaml"))
    yaml_b = next(p for p in paths_b if p.endswith(".yaml"))
    assert fake.fs[yaml_a] and fake.fs[yaml_b]

    # wrapper 内的 load_cases 指向各自的命名空间 YAML
    py_a = next(p for p in paths_a if p.endswith(".py"))
    assert "__u1s101.yaml" in fake.fs[py_a]
    assert "__u2s202.yaml" not in fake.fs[py_a]

    assert suite_a.status == "synced" and suite_b.status == "synced"
    assert suite_a.worker_path != suite_b.worker_path
