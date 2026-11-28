"""测试基建 —— 全局 fixture。

分层约定（见 简历/auto_chat_exec_plan.md §4）：
  L1 单元：纯函数 + Fake 对象，无网络、无 DB
  L2 集成：ASGI TestClient + FakeLLM/FakeRAG/FakeSSH，内存 DB
  L3 E2E ：真实链路，marker `live`，与 CI 隔离

原则：Mock 与真实分层永不混用 —— CI 默认全 mock，live 必须显式 marker。
"""
from __future__ import annotations

import pytest


# ── 共用数据工厂 ─────────────────────────────────────────────────────────

# validate_files 要求的必填字段（与 mcp_tools._REQUIRED_CASE_FIELDS 对齐）
REQUIRED_CASE_FIELDS = ("id", "title", "steps", "result", "marks",
                        "method", "endpoint", "expected_status")


def make_case(case_id: str = "TC-01", **overrides) -> dict:
    """构造一条合规的 YAML 用例字段映射。

    注意 endpoint 默认用 SonicOS 真实风格：PUT 走集合路径（body 带资源对象），
    而非 RESTful 直觉的 /name/{NAME} 具名路径（库中 PUT 只有集合形态）。
    """
    case = {
        "id": case_id,
        "title": "配置 X3 接口为 LAN zone",
        "steps": ["PUT /sonicos/interfaces/ipv4", "GET 校验"],
        "result": "GET 返回 200 且 zone=LAN",
        "marks": ["api", "interfaces"],
        "method": "PUT",
        "endpoint": "/sonicos/interfaces/ipv4",
        "expected_status": 200,
    }
    case.update(overrides)
    return case


def make_yaml_case(case_id: str = "TC-01", **overrides) -> dict:
    """构造 {case_id: case} 的顶层映射。"""
    return {case_id: make_case(case_id, **overrides)}


def make_suite_files(*, yaml_id: str = "TC-01", wrapper: str | None = None) -> list[dict]:
    """构造三件套（YAML + Python wrapper + manifest）供校验器使用。"""
    import json
    import yaml

    wrapper = wrapper or (
        "from tests.api.bin.api_helpers import CRUDBaseTest, load_cases\n"
        "import pytest\n\n"
        "@pytest.mark.parametrize('case', load_cases('interfaces', 'ai_interfaces_cases.yaml'))\n"
        "class TestInterfaces(CRUDBaseTest):\n"
        "    pass\n"
    )
    return [
        {"name": "ai_interfaces_cases.yaml", "language": "yaml",
         "content": yaml.safe_dump(make_yaml_case(yaml_id), allow_unicode=True)},
        {"name": "test_interfaces_generated.py", "language": "python", "content": wrapper},
        {"name": "manifest.json", "language": "json",
         "content": json.dumps({"module": "interfaces", "framework": True,
                                "test_file": "test_interfaces_generated.py",
                                "yaml_file": "ai_interfaces_cases.yaml"})},
    ]


def make_suite_output():
    """构造一个可通过 pydantic 校验的 AgentSuiteOutput（供 AD-09 走到 done）。"""
    from app.core.suite_schemas import AgentSuiteOutput

    files = make_suite_files()
    return AgentSuiteOutput.model_validate({
        "summary": "配置 X3 接口为 LAN zone 的接口测试套件",
        "test_type": "api",
        "module": "interfaces",
        "files": [{"name": f["name"], "language": f["language"], "content": f["content"]}
                  for f in files],
        "manifest": {"module": "interfaces", "framework": True,
                     "test_file": "test_interfaces_generated.py",
                     "yaml_file": "ai_interfaces_cases.yaml"},
    })


@pytest.fixture
def suite_files() -> list[dict]:
    """一套合规的三件套。"""
    return make_suite_files()
