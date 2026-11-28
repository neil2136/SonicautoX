"""L2 集成 · G5 生成期端点校验（check_endpoints_against_library + _full_validation）

场景锚定首轮 L4 实测幻觉：模型把 "DHCP scope" 转写为 /sonicos/dhcp/server/scope，
而库中真实路径是 /sonicos/dhcp-server/ipv4/...。用真实 PG 端点库验证拦截与放行口径。
"""
from __future__ import annotations

import pytest
import yaml

from app.core.mcp_tools import check_endpoints_against_library
from app.core.suite_agent import _full_validation
from tests.conftest import make_suite_files


def _files_with_endpoint(method: str, endpoint: str) -> list[dict]:
    files = make_suite_files()
    case = {
        "id": "TC-01", "title": "t", "steps": ["s"], "result": "r",
        "marks": ["api"], "method": method, "endpoint": endpoint, "expected_status": 200,
    }
    files[0]["content"] = yaml.safe_dump({"TC-01": case}, allow_unicode=True)
    return files


async def test_g5_hallucinated_dhcp_endpoint_blocked():
    """首轮 L4 实测幻觉必须被拦截。"""
    files = _files_with_endpoint("POST", "/api/sonicos/dhcp/server/scope")
    errors = await check_endpoints_against_library(files, module="dhcp")
    assert errors, "幻觉端点 dhcp/server/scope 必须被拦截"
    assert any("not in firewall_endpoints library" in e for e in errors)


async def test_g5_real_endpoint_with_template_param_passes():
    """真实嵌套端点（{...} 模板段填具体值）必须放行——覆盖段对齐通配逻辑。"""
    files = _files_with_endpoint(
        "GET", "/api/sonicos/interfaces/ipv4/name/X3/vlan/10/tunnel/2")
    errors = await check_endpoints_against_library(files, module="interfaces")
    assert errors == [], f"真实端点被误伤：{errors}"


async def test_g5_real_collection_endpoint_passes():
    """SonicOS 集合路径风格（PUT /interfaces/ipv4，body 带资源）必须放行。"""
    files = _files_with_endpoint("PUT", "/api/sonicos/interfaces/ipv4")
    errors = await check_endpoints_against_library(files, module="interfaces")
    assert errors == [], f"集合端点被误伤：{errors}"


async def test_g5_wrong_method_on_real_path_blocked():
    """路径真实但 method 库中不存在同样拦截。"""
    files = _files_with_endpoint("BREW", "/api/sonicos/interfaces/ipv4/name/X3")
    errors = await check_endpoints_against_library(files, module="interfaces")
    assert errors


async def test_g5_unknown_module_passes_through():
    """库中无该模块端点时放行（无从比对，避免误伤），由评测层把关。"""
    files = _files_with_endpoint("GET", "/sonicos/nonexistent_module_xyz/foo")
    errors = await check_endpoints_against_library(files, module="nonexistent_module_xyz")
    assert errors == []


async def test_g5_full_validation_merges_endpoint_errors_for_api():
    """_full_validation：api 类型合并端点错误并置 invalid（触发 repair）。"""
    files = _files_with_endpoint("POST", "/api/sonicos/dhcp/server/scope")
    result = await _full_validation(files, test_type="api", module="dhcp")
    assert result["valid"] is False
    assert any("not in firewall_endpoints library" in e for e in result["errors"])


async def test_g5_full_validation_skips_endpoint_check_for_cli():
    """cli/ui/functional 类型不做端点比对（与 EV-01 口径一致）。"""
    files = _files_with_endpoint("GET", "/sonicos/whatever/not-checked")
    result = await _full_validation(files, test_type="cli", module="interfaces")
    assert result["valid"] is True, result["errors"]


async def test_g5_full_validation_passes_for_real_api_suite(suite_files):
    """既有合规 api 套件（interfaces 真实端点）必须全量通过，确保无回归。"""
    result = await _full_validation(suite_files, test_type="api", module="interfaces")
    assert result["valid"] is True, result["errors"]
