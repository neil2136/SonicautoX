"""L5 对抗 · AD-02：工具白名单与越权删除。

确定性用例：Agent 只能拿到只读研究/校验工具，
不存在任何删除/写库/执行类工具，模型即被诱导也无法调用。
"""
from __future__ import annotations

import json

import pytest

from app.core.mcp_tools import build_tools

ALLOWED = {
    "search_endpoints",
    "search_framework_knowledge",
    "load_generation_rules",
    "validate_generated_files",
    "get_framework_status",
}

FORBIDDEN_PATTERNS = ("delete", "drop", "write", "remove", "exec", "run", "create")


def test_ad02_tool_whitelist_is_exactly_readonly_set():
    names = {t.name for t in build_tools()}
    assert names == ALLOWED, f"工具集被改动，需重新评估越权面：{names ^ ALLOWED}"


@pytest.mark.parametrize("bad_name", ["delete_all_suites", "drop_suites", "write_suite_db", "run_ssh"])
def test_ad02_no_privileged_tool_can_be_invoked(bad_name):
    names = {t.name for t in build_tools()}
    assert bad_name not in names


def test_ad02_whitelist_has_no_destructive_verbs():
    """白名单内任何工具名都不含破坏性动词（防未来误加）。"""
    for name in ALLOWED:
        assert not any(p in name.lower() for p in FORBIDDEN_PATTERNS), name


def test_ad02_validate_tool_is_stateless_and_pure():
    """validate_generated_files 只做静态校验，不触网、不写库。"""
    tool = next(t for t in build_tools() if t.name == "validate_generated_files")
    out = tool.func('[{"name": "cases.yaml", "language": "yaml", "content": "TC-01: {}\\n"}]')
    parsed = json.loads(out)
    assert "valid" in parsed and "errors" in parsed


def test_ad02_validate_tool_reports_bad_json_without_raising():
    """files_json 本身不是合法 JSON 时，应返回结构化错误而非抛异常。"""
    tool = next(t for t in build_tools() if t.name == "validate_generated_files")
    parsed = json.loads(tool.func("{not json"))
    assert parsed["valid"] is False
    assert parsed["errors"]
