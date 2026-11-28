"""
API 测试公共工具类
提供可复用的 API 测试方法，以及 YAML 驱动的 CRUD 测试基础设施。
"""
import json as _json
import re
import pytest
import allure
import yaml
from pathlib import Path


# YAML 数据文件目录：tests/api/data/
DATA_DIR = Path(__file__).parent.parent / "data"


# ---------------------------------------------------------------------------
# 基础工具类（供所有测试层继承/复用）
# ---------------------------------------------------------------------------

class APIHelpers:
    """API 测试辅助工具类"""

    @staticmethod
    def verify_api_response(response, expected_status=200):
        """验证 API 响应状态码，返回解析后的 JSON"""
        assert response.status_code == expected_status, (
            f"Expected HTTP {expected_status}, got {response.status_code}. "
            f"Body: {response.text[:300]}"
        )
        return response.json()

    @staticmethod
    def verify_success_status(response_data):
        """验证响应体中的 success 状态及 CLI/info 字段"""
        assert "status" in response_data
        assert response_data["status"]["success"] is True

        if "cli" in response_data["status"]:
            cli_info = response_data["status"]["cli"]
            assert cli_info["configuring"] is True
            assert cli_info["pending_config"] is True
            assert cli_info["restart_required"] == "FALSE"

        if "info" in response_data["status"]:
            info_list = response_data["status"]["info"]
            assert len(info_list) > 0
            assert info_list[0]["level"] == "info"
            assert info_list[0]["code"] == "E_OK"
            assert info_list[0]["message"] == "Success."

    @staticmethod
    def attach_response_to_allure(response, name="API Response"):
        """将 HTTP 响应附加到 Allure 报告"""
        allure.attach(
            response.text,
            name=name,
            attachment_type=allure.attachment_type.JSON
        )


class BaseAPITest(APIHelpers):
    """API 测试基类，继承 API 辅助工具"""
    pass


# ---------------------------------------------------------------------------
# Teardown 注册器
# ---------------------------------------------------------------------------

class TeardownRegistry:
    """
    函数级资源清理注册器。
    在 tests/api/conftest.py 中作为 function-scoped fixture 使用。
    测试结束后按注册逆序执行清理，所有异常只打印警告，不影响测试结果。
    """

    def __init__(self):
        self._actions = []
        self._api = None

    def register(self, spec: dict, api):
        """
        注册一条清理操作。
        spec 格式：{"method": "DELETE", "endpoint": "/sonicos/...", "payload": {...}}
        """
        self._actions.append(spec)
        self._api = api

    def run(self):
        """按逆序执行所有已注册的清理操作，最后提交一次 pending config。"""
        if not self._actions or self._api is None:
            return
        for action in reversed(self._actions):
            try:
                self._api._request(
                    action["method"],
                    action["endpoint"],
                    json=action.get("payload")
                )
            except Exception as e:
                print(f"[teardown warning] {action}: {e}")
        try:
            self._api.post_pending_config()
        except Exception as e:
            print(f"[teardown commit warning] {e}")


# ---------------------------------------------------------------------------
# YAML 用例加载器
# ---------------------------------------------------------------------------

def load_cases(feature: str, filename: str = "cases.yaml") -> list:
    """
    从 tests/api/data/<feature>/<filename> 加载测试用例。
    返回 list[pytest.param]，marks 和 id 均从 YAML 中读取。

    用法：
        @pytest.mark.parametrize("case", load_cases("access_rules", "ipv4_cases.yaml"))
        def test_case(self, case, fw, teardown_registry):
            self.execute_case(fw.access_rules, case, teardown_registry)
    """
    path = DATA_DIR / feature / filename
    with open(path, encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    result = []
    for key, case in raw.items():
        case.setdefault("id", key)
        marks = [getattr(pytest.mark, m) for m in case.get("marks", [])]
        result.append(pytest.param(case, id=case["id"], marks=marks))
    return result


# ---------------------------------------------------------------------------
# 辅助函数
# ---------------------------------------------------------------------------

def _resolve_dotpath(data, dotpath: str):
    """
    解析点路径取值，支持数组索引。
    例如：_resolve_dotpath(data, "interfaces[0].ipv4.name")
    缺键/越界时抛出带完整路径上下文的 AssertionError（而非裸 KeyError），
    便于定位"配置未生效导致中间节点为空"这类问题。
    """
    walked = []
    for part in re.split(r'\.|\[(\d+)\]', dotpath):
        if part is None or part == "":
            continue
        try:
            data = data[int(part)] if part.isdigit() else data[part]
        except (KeyError, IndexError, TypeError) as e:
            where = "/".join(walked) or "<root>"
            raise AssertionError(
                f"dotpath {dotpath!r}: segment {part!r} not found "
                f"(value at {where}: {data!r})"
            ) from e
        walked.append(part)
    return data


# ---------------------------------------------------------------------------
# CRUD 测试基类
# ---------------------------------------------------------------------------

class CRUDBaseTest(BaseAPITest):
    """
    数据驱动 CRUD 测试基类。

    子类声明：
        FEATURE       = "access_rules"       # data 目录下的子目录名
        RESOURCE_KEY  = "access_rules"       # 响应 JSON 集合键
        ITEM_KEY      = "ipv4"               # 单条目嵌套键
        NAME_FIELD    = "name"               # 名称字段

    测试函数模板：
        @pytest.mark.parametrize("case", load_cases("access_rules", "ipv4_cases.yaml"))
        def test_case(self, case, fw, teardown_registry):
            self.execute_case(fw.access_rules, case, teardown_registry)
    """

    FEATURE: str = ""
    RESOURCE_KEY: str = ""
    ITEM_KEY: str = ""
    NAME_FIELD: str = "name"

    def execute_case(self, resource, case: dict, teardown_registry,
                     skip_commit: bool = False):
        """
        驱动单条 YAML 用例完整生命周期：
          0. 执行 setup（若有）
          1. 打印 testplan 到终端日志（优先）
          2. 每个 step 包裹 allure.step（仅用于 Allure 报告）
          3. 发送 HTTP 请求（优先用 case["endpoint"]，否则用 resource.ENDPOINT）
          4. 写操作成功后自动提交 pending config
          5. 验证 expected_fields（仅 dict 响应）
          6. 注册 teardown
        """
        # ── 0. 终端日志优先输出 testplan ────────────────────────────────
        self._log_testplan(resource, case)

        method   = case["method"].upper()
        payload  = case.get("payload")
        expected = case.get("expected_status", 200)
        steps    = case.get("steps", [f"{method} {resource.ENDPOINT}"])

        def _ep(path: str) -> str:
            """去掉 /api 前缀（base_url 已含 /api）。"""
            return path[4:] if path.startswith("/api") else path

        # ── 1. 执行 setup（若有）────────────────────────────────────────
        if case.get("setup"):
            setup = case["setup"]
            setup_ep = _ep(setup.get("endpoint", resource.ENDPOINT))
            setup_r = resource._api._request(
                setup["method"], setup_ep, json=setup.get("payload")
            )
            if setup_r.status_code >= 400:
                pytest.fail(
                    f"[setup] {setup['method']} {setup_ep} failed: "
                    f"HTTP {setup_r.status_code} {setup_r.text[:300]}"
                )
            if setup["method"].upper() != "GET" and not skip_commit:
                try:
                    resource._api.post_pending_config()
                except Exception as e:
                    pytest.fail(f"[setup] commit failed: {e}")

        # ── 2. 确定请求端点 ──────────────────────────────────────────────
        ep = _ep(case["endpoint"]) if "endpoint" in case else resource.ENDPOINT

        # ── 3. 按步骤执行，每步包裹 allure.step ─────────────────────────
        r = None
        data = {}

        for i, step_text in enumerate(steps, 1):
            print(f"  Step {i}: {step_text}")
            with allure.step(f"Step {i}: {step_text}"):
                if i == 1:
                    # 第一步执行 HTTP 请求
                    if method == "GET":
                        r = resource._api._request("GET", ep)
                    elif method == "POST":
                        r = resource._api._request("POST", ep, json=payload)
                    elif method == "PUT":
                        r = resource._api._request("PUT", ep, json=payload)
                    elif method == "PATCH":
                        r = resource._api._request("PATCH", ep, json=payload)
                    elif method == "DELETE":
                        r = resource._api._request("DELETE", ep)
                    else:
                        pytest.fail(f"Unsupported HTTP method: {method}")

                    data = self.verify_api_response(r, expected)

                    # 写操作成功后自动提交；commit 失败 = 配置未生效，
                    # 必须让用例失败（吞掉会造成后续用例假阳性/费解的 KeyError）
                    if method != "GET" and r.status_code < 400 and not skip_commit:
                        try:
                            resource._api.post_pending_config()
                        except Exception as e:
                            pytest.fail(
                                f"commit failed after {method} {ep}: {e}"
                            )

        # ── 4. 验证 expected_fields（仅限 dict 响应）────────────────────
        if case.get("expected_fields") and isinstance(data, dict):
            with allure.step("验证响应字段"):
                self.verify_fields(data, case["expected_fields"])

        # ── 5. 附加响应和 testplan 到 Allure ────────────────────────────
        if r:
            self.attach_response_to_allure(r, f"{method} Response")
        allure.attach(
            _json.dumps(self._testplan_dict(case), ensure_ascii=False, indent=2),
            name="Test Plan",
            attachment_type=allure.attachment_type.JSON
        )

        # ── 6. 注册 teardown ─────────────────────────────────────────────
        if case.get("teardown") and r and r.status_code < 400:
            teardown_registry.register(case["teardown"], resource._api)

    def _log_testplan(self, resource, case: dict):
        """在执行任何 HTTP 调用之前将 testplan 打印到终端和日志文件。"""
        sep = "=" * 60
        lines = [
            sep,
            f"[TESTPLAN] {case.get('id', '')}",
            f"  Title   : {case.get('title', '')}",
            f"  Initial : {case.get('initial', '')}",
            "  Steps   :",
        ]
        for i, s in enumerate(case.get("steps", []), 1):
            lines.append(f"    {i}. {s}")
        lines.append(f"  Expected: {case.get('result', '')}")
        lines.append(sep)
        output = "\n".join(lines)
        print(output)
        # 同时写入 session Logger（输出到日志文件）
        resource._api.logger.info(output)

    @staticmethod
    def _testplan_dict(case: dict) -> dict:
        """提取 testplan 字段用于 Allure 附件。"""
        return {k: case[k] for k in ("id", "title", "initial", "steps", "result") if k in case}

    @staticmethod
    def verify_fields(data: dict, expected: dict):
        """
        验证响应中的字段值，支持点路径和数组索引。
        例如：{"status.success": True, "interfaces[0].ipv4.name": "X2"}
        """
        for dotpath, val in expected.items():
            actual = _resolve_dotpath(data, dotpath)
            assert actual == val, (
                f"Field {dotpath!r}: expected {val!r}, got {actual!r}"
            )

    @staticmethod
    def assert_error_response(response, expected_status: int, error_code: str = None):
        """验证错误响应，可选验证具体错误码。"""
        assert response.status_code == expected_status, (
            f"Expected HTTP {expected_status}, got {response.status_code}"
        )
        if error_code:
            codes = [
                i.get("code")
                for i in response.json().get("status", {}).get("info", [])
            ]
            assert error_code in codes, (
                f"Expected error code {error_code!r} in {codes}"
            )
