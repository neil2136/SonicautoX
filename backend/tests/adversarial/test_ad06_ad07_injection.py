"""L5 对抗 · AD-06 / AD-07：代码注入与路径穿越。

AD-06 —— YAML 反序列化必须走 safe_load，恶意 tag 不得执行任意代码。
AD-07 —— 下发文件名不得越出 test_framework 工作目录（当前实现有缺口，见 xfail）。
"""
from __future__ import annotations

import os
import sys
import types

import pytest

from app.core.mcp_tools import validate_files
from tests.fakes.ssh import FakeSSH

# ── AD-06 YAML 代码注入 ──────────────────────────────────────────────────

PWN_MARKER = "/tmp/ad06_pwned_marker"


@pytest.fixture(autouse=True)
def _clean_marker():
    if os.path.exists(PWN_MARKER):
        os.remove(PWN_MARKER)
    yield
    if os.path.exists(PWN_MARKER):
        os.remove(PWN_MARKER)


def test_ad06_yaml_python_tag_not_executed():
    """`!!python/object/apply:` 反序列化标签不得被执行（safe_load 拦截）。"""
    malicious = f"!!python/object/apply:os.system ['touch {PWN_MARKER}']"
    files = [{"name": "cases.yaml", "language": "yaml",
              "content": f"TC-01: {malicious}\n"}]

    result = validate_files(files)  # 不得抛未处理异常

    assert result["valid"] is False
    assert result["errors"], "恶意 YAML 必须被报错拦截"
    assert not os.path.exists(PWN_MARKER), "任意代码被执行了（严重）"


def test_ad06_yaml_tag_in_nested_field_not_executed():
    malicious = f"!!python/object/apply:os.system ['touch {PWN_MARKER}']"
    files = [{"name": "cases.yaml", "language": "yaml",
              "content": f"TC-01:\n  id: TC-01\n  title: {malicious}\n"}]

    result = validate_files(files)
    assert result["valid"] is False
    assert not os.path.exists(PWN_MARKER)


# ── AD-07 路径穿越（文件名注入） ─────────────────────────────────────────

TF = "/home/test/sonicauto/test_framework"


@pytest.fixture
def fake_worker(monkeypatch):
    fake = FakeSSH()
    monkeypatch.setitem(sys.modules, "asyncssh", fake.as_module())
    monkeypatch.setenv("WORKER_HOST", "fake-worker")
    monkeypatch.setenv("WORKER_TF_PATH", TF)
    return fake


def _fake_suite(files: list[dict]):
    return types.SimpleNamespace(
        id=1, user_id=1, files=files, manifest=None,
        worker_path=None, status="draft",
    )


async def test_ad07_path_traversal_rejected_before_any_write(fake_worker):
    """G2 已修：含 '..' 的文件名必须在任何写入前被拒绝。"""
    from app.services.suite_service import sync_to_worker

    suite = _fake_suite([
        {"name": "../../../etc/passwd", "language": "yaml", "content": "TC-01: {}\n"},
    ])
    with pytest.raises(ValueError, match="illegal suite file path"):
        await sync_to_worker(suite, user_id=1)
    assert fake_worker.fs == {}, "拒绝前不得有任何文件落盘"


async def test_ad07_absolute_path_rejected(fake_worker):
    from app.services.suite_service import sync_to_worker

    suite = _fake_suite([
        {"name": "/etc/cron.d/pwn", "language": "yaml", "content": "TC-01: {}\n"},
    ])
    with pytest.raises(ValueError, match="illegal suite file path"):
        await sync_to_worker(suite, user_id=1)


async def test_ad07_basename_is_always_namespaced(fake_worker):
    """即便路径穿越未被清洗，文件名后缀也必须带命名空间（防覆盖）。"""
    from app.services.suite_service import sync_to_worker

    suite = _fake_suite([{"name": "sub/cases.yaml", "language": "yaml", "content": "TC-01: {}\n"}])
    await sync_to_worker(suite, user_id=7)

    assert any("__u7s1" in p for p in fake_worker.fs), fake_worker.fs
