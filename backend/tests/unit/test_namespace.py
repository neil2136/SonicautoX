"""L1 单元 · UT-07 / UT-08：多用户命名空间与 wrapper 改写（suite_service.py:154-195）

UT-08 在此验证“改写规则”本身（真实正则 _LOAD_CASES_RE + 真实 _ns）；
完整的 sync_to_worker 落盘行为由 L2 集成用例（FakeSSH）覆盖。
"""
from __future__ import annotations

import re

import pytest

from app.services.suite_service import _ns, _LOAD_CASES_RE

NS_RE = re.compile(r"__u\d+s\d+")


# ── UT-07 _ns 后缀生成正确性 ────────────────────────────────────────────
@pytest.mark.parametrize("name,uid,sid,expected", [
    ("ai_interfaces_cases.yaml", 1, 2, "ai_interfaces_cases__u1s2.yaml"),
    ("test_x.py", 12, 345, "test_x__u12s345.py"),
    ("nested/dir/cases.yaml", 7, 9, "nested/dir/cases__u7s9.yaml"),
], ids=["yaml", "py", "nested-path"])
def test_ut07_namespace_suffix(name, uid, sid, expected):
    out = _ns(name, uid, sid)
    assert out == expected
    assert NS_RE.search(out), f"输出不符合 __u\\d+s\\d+ 契约：{out}"


def test_ut07_no_extension():
    """无扩展名文件也要能加上命名空间（_ns 的分支）。"""
    out = _ns("cases", 3, 4)
    assert out == "cases__u3s4"


# ── UT-08 wrapper 中 load_cases() 重写指向命名空间 YAML ──────────────────
def _rewrite_like_sync(content: str, user_id: int, suite_id: int) -> str:
    """等价于 sync_to_worker._rewrite_py：单引号/双引号都要能被替换。"""
    return _LOAD_CASES_RE.sub(
        lambda m: f'load_cases({m.group(1)}{m.group(2)}{m.group(1)}, '
                  f'"{_ns(m.group(3), user_id, suite_id)}")',
        content,
    )


@pytest.mark.parametrize("quote", ['"', "'"], ids=["double", "single"])
def test_ut08_load_cases_rewritten_to_namespaced_yaml(quote):
    wrapper = (
        "from tests.api.bin.api_helpers import CRUDBaseTest, load_cases\n"
        f"@pytest.mark.parametrize('case', load_cases({quote}interfaces{quote}, "
        f"{quote}ai_interfaces_cases.yaml{quote}))\n"
        "class TestInterfaces(CRUDBaseTest):\n    pass\n"
    )
    out = _rewrite_like_sync(wrapper, user_id=1, suite_id=2)

    # 第二个参数（YAML 文件名）被重写为命名空间版本；改写输出统一使用双引号
    assert f'load_cases({quote}interfaces{quote}, "ai_interfaces_cases__u1s2.yaml")' in out
    # 第一个参数（feature 名）保持原样，且保留原有引号风格
    assert "interfaces" in out


def test_ut08_no_match_leaves_content_untouched():
    """没有 load_cases 调用时不应改动内容（避免误伤）。"""
    src = "import pytest\n\ndef test_x():\n    assert True\n"
    assert _rewrite_like_sync(src, 1, 2) == src


def test_ut08_rewrite_same_pristine_content_is_stable():
    """真实 sync 每次都从 DB 取**未改写**的原始内容重写 → 同一输入结果一致。

    注：若把已改写过的内容再喂回本函数，命名空间会叠加
    （`cases__u1s2__u1s2.yaml`）；sync 依赖“始终用原始内容”这一前提，
    因此该叠加不会在真实链路中发生，此用例锁定实际不变量。
    """
    original = "load_cases('interfaces', 'cases.yaml')\n"
    a = _rewrite_like_sync(original, 1, 2)
    b = _rewrite_like_sync(original, 1, 2)
    assert a == b
    assert a.count("__u1s2") == 1
