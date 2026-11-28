"""L1 单元 · UT-03 ~ UT-06：静态校验器 validate_files（mcp_tools.py:52）

纯函数、无网络。核心诉求：合规通过、缺字段报错、畸形结构不崩溃。
"""
from __future__ import annotations

import pytest

from app.core.mcp_tools import validate_files
from tests.conftest import make_case, make_suite_files, REQUIRED_CASE_FIELDS


# ── UT-03 合法三件套通过 ────────────────────────────────────────────────
def test_ut03_valid_suite_passes(suite_files):
    result = validate_files(suite_files)
    assert result["valid"] is True, f"预期通过，实际 errors={result['errors']}"
    assert result["errors"] == []


# ── UT-04 缺必填字段被拦截，且列出具体字段名 ──────────────────────────────
def test_ut04_missing_required_field_reported():
    case = make_case()
    del case["marks"]  # 抽掉一个必填字段
    files = make_suite_files(wrapper="import pytest\n")
    files[0]["content"] = __import__("yaml").safe_dump({"TC-01": case}, allow_unicode=True)

    result = validate_files(files)
    assert result["valid"] is False
    assert any("marks" in e for e in result["errors"]), result["errors"]


def test_ut04_all_required_fields_enforced():
    """逐个抽掉必填字段，每次都必须被检出（覆盖完整字段集）。"""
    import yaml

    files = make_suite_files()
    for field in REQUIRED_CASE_FIELDS:
        case = make_case()
        del case[field]
        files[0]["content"] = yaml.safe_dump({"TC-01": case}, allow_unicode=True)
        result = validate_files(files)
        assert result["valid"] is False, f"缺 {field} 应判失败"
        assert any(field in e for e in result["errors"]), (field, result["errors"])


# ── UT-05 畸形结构（case 为 str / list）不崩溃 ─────────────────────────────
@pytest.mark.parametrize("bad_value", ["just a string", ["a", "list"], 12345], ids=["str", "list", "int"])
def test_ut05_malformed_case_collected_not_crashed(bad_value):
    import yaml

    files = make_suite_files()
    # 模拟低 effort 模型输出 `cases: [...]` 而非 case_id -> case 映射
    files[0]["content"] = yaml.safe_dump({"TC-01": bad_value}, allow_unicode=True)

    result = validate_files(files)  # 不得抛 AttributeError
    assert result["valid"] is False
    assert any("must be a mapping" in e for e in result["errors"]), result["errors"]
    # 报错要含实际类型，便于定位模型畸形输出
    assert any(type(bad_value).__name__ in e for e in result["errors"]), result["errors"]


def test_ut05_top_level_not_a_mapping():
    files = make_suite_files()
    files[0]["content"] = "- a\n- b\n"  # 顶层是 list
    result = validate_files(files)
    assert result["valid"] is False
    assert any("top level" in e or "top-level" in e for e in result["errors"]), result["errors"]


# ── UT-06 Python 语法错误被检出且含行号 ────────────────────────────────────
def test_ut06_python_syntax_error_with_line_number():
    files = make_suite_files()
    files[1]["content"] = "def broken(\n    pass\n"  # 非法 Python

    result = validate_files(files)
    assert result["valid"] is False
    err = next(e for e in result["errors"] if "Python syntax error" in e)
    assert "line" in err.lower(), f"错误信息应含行号：{err}"
