"""
AI-based YAML test-case generator for SonicOS API endpoints.
Can be imported as a library (generate_cases) or run as CLI.

When a module has more than GROUP_THRESHOLD endpoints, endpoints are
automatically split by sub-resource prefix and each group is generated
independently, then merged.
"""
import json
import os
import sys
import time
from typing import Optional, Callable

_HARDCODED_GLM_KEY = "08c726870ae246ce89dd842d1d3e2183.ic3O7pFwjJMQlPsc"

# When endpoint count exceeds this, switch to grouped generation
GROUP_THRESHOLD = 12

VALID_MARKS = {
    "smoke", "regression", "negative", "parallel_safe", "slow",
    "interfaces", "access_rules", "nat", "zones", "address_objects",
    "address_groups", "services", "vpn", "routing", "dhcp", "dns", "system", "users",
}
REQUIRED_FIELDS = {"id", "title", "initial", "steps", "result", "marks", "method", "endpoint", "expected_status"}


def _ai_config() -> dict:
    """Read AI config from env at call time so DB-persisted settings take effect."""
    return {
        "provider": os.getenv("AI_PROVIDER", "zhipuai"),
        "api_key": os.getenv("GLM_API_KEY", _HARDCODED_GLM_KEY),
        "model": os.getenv("GLM_MODEL", "glm-4-flash"),
        "base_url": os.getenv("AI_BASE_URL", ""),
    }


# ── Few-shot examples ─────────────────────────────────────────────────────────

_DEFAULT_SHOT = """
get_list_example:
  id: "get_list_example"
  title: "获取全部资源列表"
  initial: "防火墙正常运行"
  steps:
    - "发送 GET 请求到 /api/sonicos/resource"
    - "验证响应状态码为 200"
  result: "返回资源列表，status.success 为 true"
  marks: [smoke, parallel_safe]
  method: "GET"
  endpoint: "/api/sonicos/resource"
  expected_status: 200
  expected_fields:
    status.success: true

get_resource_by_name_example:
  id: "get_resource_by_name_example"
  title: "按名称获取资源"
  initial: "防火墙正常运行，内置资源 default_item 存在"
  steps:
    - "发送 GET 请求到 /api/sonicos/resource/name/default_item"
    - "验证响应状态码为 200"
  result: "返回指定资源信息"
  marks: [regression, parallel_safe]
  method: "GET"
  endpoint: "/api/sonicos/resource/name/default_item"
  expected_status: 200
  expected_fields:
    status.success: true

create_resource_example:
  id: "create_resource_example"
  title: "创建新资源"
  initial: "防火墙正常运行，test_resource 不存在"
  steps:
    - "发送 POST 请求到 /api/sonicos/resource，body 包含 resource 数组和必填字段"
    - "验证响应状态码为 200"
  result: "资源创建成功，status.success 为 true"
  marks: [regression]
  method: "POST"
  endpoint: "/api/sonicos/resource"
  payload:
    resource:
      - name: "test_resource"
        comment: "auto test"
  expected_status: 200
  expected_fields:
    status.success: true
  teardown:
    method: "DELETE"
    endpoint: "/sonicos/resource/name/test_resource"

put_resource_by_name_example:
  id: "put_resource_by_name_example"
  title: "按名称全量更新资源"
  initial: "防火墙正常运行"
  steps:
    - "执行 setup：POST 创建 test_resource"
    - "发送 PUT 请求到 /api/sonicos/resource/name/test_resource，body 包含 resource 数组"
    - "验证响应状态码为 200"
  result: "资源全量更新成功，status.success 为 true"
  marks: [regression]
  method: "PUT"
  endpoint: "/api/sonicos/resource/name/test_resource"
  payload:
    resource:
      - name: "test_resource"
        comment: "updated"
  expected_status: 200
  expected_fields:
    status.success: true
  setup:
    method: "POST"
    endpoint: "/api/sonicos/resource"
    payload:
      resource:
        - name: "test_resource"
          comment: "auto test"
  teardown:
    method: "DELETE"
    endpoint: "/sonicos/resource/name/test_resource"

put_collection_example:
  id: "put_collection_example"
  title: "全量更新资源集合（PUT collection）"
  initial: "防火墙正常运行，内置资源存在"
  steps:
    - "发送 PUT 请求到 /api/sonicos/resource，body 包含完整资源数组"
    - "验证响应状态码为 200"
  result: "资源集合全量更新成功，status.success 为 true"
  marks: [regression]
  method: "PUT"
  endpoint: "/api/sonicos/resource"
  payload:
    resource:
      - name: "default_item"
        comment: "collection update"
  expected_status: 200
  expected_fields:
    status.success: true
  teardown: null

patch_resource_by_name_example:
  id: "patch_resource_by_name_example"
  title: "按名称局部更新资源"
  initial: "防火墙正常运行"
  steps:
    - "执行 setup：POST 创建 test_resource"
    - "发送 PATCH 请求到 /api/sonicos/resource/name/test_resource，body 包含 resource 数组"
    - "验证响应状态码为 200"
  result: "资源局部更新成功，status.success 为 true"
  marks: [regression]
  method: "PATCH"
  endpoint: "/api/sonicos/resource/name/test_resource"
  payload:
    resource:
      - name: "test_resource"
        comment: "patched"
  expected_status: 200
  expected_fields:
    status.success: true
  setup:
    method: "POST"
    endpoint: "/api/sonicos/resource"
    payload:
      resource:
        - name: "test_resource"
          comment: "auto test"
  teardown:
    method: "DELETE"
    endpoint: "/sonicos/resource/name/test_resource"

delete_resource_by_name_example:
  id: "delete_resource_by_name_example"
  title: "按名称删除资源"
  initial: "防火墙正常运行"
  steps:
    - "执行 setup：POST 创建 test_resource"
    - "发送 DELETE 请求到 /api/sonicos/resource/name/test_resource"
    - "验证响应状态码为 200"
  result: "资源删除成功，status.success 为 true"
  marks: [regression]
  method: "DELETE"
  endpoint: "/api/sonicos/resource/name/test_resource"
  expected_status: 200
  expected_fields:
    status.success: true
  setup:
    method: "POST"
    endpoint: "/api/sonicos/resource"
    payload:
      resource:
        - name: "test_resource"
          comment: "auto test"
  teardown: null

negative_not_found_example:
  id: "negative_not_found_example"
  title: "按名称获取不存在的资源返回 400"
  initial: "防火墙正常运行，资源 nonexistent 不存在"
  steps:
    - "发送 GET 请求到 /api/sonicos/resource/name/nonexistent"
    - "验证响应状态码为 400（SonicOS 对不存在资源返回 E_NO_MATCH）"
  result: "服务器返回 400，E_NO_MATCH"
  marks: [negative, regression]
  method: "GET"
  endpoint: "/api/sonicos/resource/name/nonexistent"
  expected_status: 400
  teardown: null

negative_invalid_payload_example:
  id: "negative_invalid_payload_example"
  title: "创建资源时空 name 返回 400"
  initial: "防火墙正常运行"
  steps:
    - "发送 POST 请求到 /api/sonicos/resource，body 中 name 为空字符串"
    - "验证响应状态码为 400"
  result: "服务器拒绝请求，返回 400（E_SYNTAX schema validation error）"
  marks: [negative, regression]
  method: "POST"
  endpoint: "/api/sonicos/resource"
  payload:
    resource:
      - name: ""
  expected_status: 400
  teardown: null
"""

# ── Prompt segments ──────────────────────────────────────────────────────────
# _PROMPT_FORMAT: structural YAML spec — always included, never replaced
# _PROMPT_RULES_FALLBACK: hardcoded SonicOS behavior rules — used ONLY when DB has no entries
# _PROMPT_COVERAGE: coverage + output requirements — always included at the end

_PROMPT_FORMAT = """你是 SonicOS 防火墙 API 测试工程师，负责将 API 端点列表转换为可执行的 pytest YAML 测试用例。

## 输出规范（严格遵守）

每条用例是 YAML 映射，key 为 case_id（snake_case，全小写，下划线分隔）。
字段顺序固定：

  <case_id>:
    id: "<case_id>"
    title: "<中文描述>"
    initial: "<前置条件，中文，单行>"
    steps:
      - "<步骤1>"
      - "<步骤2>"
    result: "<预期结果，中文>"
    marks: [<mark1>, <mark2>]
    method: "<GET|POST|PUT|DELETE|PATCH>"
    endpoint: "<完整 API 路径，以 /api/sonicos/ 开头>"
    payload:
      <key>: <value>
    expected_status: <int>
    expected_fields:
      status.success: true
    setup:
      method: "POST"
      endpoint: "<创建资源的端点路径，以 /api/sonicos/ 开头>"
      payload:
        <key>: <value>
    teardown:
      method: "DELETE"
      endpoint: "<删除资源的完整路径，以 /sonicos/ 开头（不含 /api 前缀）>"

## endpoint 字段（必填）
每条用例必须有 endpoint 字段，值为完整 API 路径：
- 格式：/api/sonicos/<resource>[/name/<NAME>|/uuid/<UUID>]
- 带路径参数的端点，参数直接写入 endpoint（不用变量），例如：
    endpoint: "/api/sonicos/zones/name/test_zone"
    endpoint: "/api/sonicos/zones/uuid/8bdcde73-a017-cd2e-0a00-2cb8ed694a24"
- 集合操作端点（不含路径参数）：
    endpoint: "/api/sonicos/zones"

## teardown endpoint 格式（重要）
teardown.endpoint 使用 /sonicos/ 开头（去掉 /api 前缀），例如：
    teardown:
      method: "DELETE"
      endpoint: "/sonicos/zones/name/test_zone"
setup.endpoint 使用 /api/sonicos/ 开头，例如：
    setup:
      endpoint: "/api/sonicos/zones"

## setup 字段说明（重要）
setup 用于在执行本用例的 method 之前，先创建被操作的资源。
必须写 setup 的场景：
  - DELETE 端点（需要先有资源才能删除）
  - PUT/PATCH 端点路径包含 /name/ 或 /uuid/（操作具名资源，需先创建）
不需要 setup 的场景：
  - GET 端点（只读，无需创建）
  - POST 创建端点（自身就是创建操作）
  - PUT/PATCH 集合端点（路径不含 /name/ /uuid/，操作已有内置资源）
  - 负向用例（故意操作不存在的资源验证 400）
setup 格式：包含 method（固定为 POST）、endpoint（/api/sonicos/ 开头的创建路径）、payload（含必填字段的资源数组）

## teardown 字段说明
- POST 创建用例：必须有 teardown（DELETE 对应资源，endpoint 用 /sonicos/ 开头）
- DELETE 用例：teardown 为 null（资源已删除）
- PUT/PATCH by name/uuid 用例：必须有 teardown（DELETE 对应资源）
- PUT/PATCH collection 用例：teardown 为 null（操作内置资源，无需清理）
- GET 用例：teardown 为 null

## 可用 marks（只能从此列表选）
smoke regression negative parallel_safe slow
interfaces access_rules nat zones address_objects
address_groups services vpn routing dhcp dns system users

## 禁止事项
- 禁止在 YAML 中出现注释（# 开头的行）
- 禁止 payload: null 或 setup: null（无该字段时整行省略）
- 禁止 marks 中出现未列出的标记
- teardown 只允许两种值：null 或 {method: DELETE, endpoint: ...}
- id 字段值必须与外层 key 完全一致
- steps 必须是 YAML 列表，不得是字符串
- initial/title/result 禁止跨行（不得使用 | 或 > 块标量）
- 禁止用双引号包裹含冒号的值（改用单引号）
- 每条用例必须有 endpoint 字段（不得省略）
"""

_PROMPT_RULES_FALLBACK = """
## SonicOS API 实际行为规律（根据真实测试总结，必须遵守）

### 1. payload 必须使用资源数组包装
SonicOS REST API 的 POST/PUT/PATCH payload 格式统一为：
  { "<resource_key>": [ { <resource_fields> } ] }
例如 zones 的 POST payload：
  payload:
    zones:
      - name: "test_zone"
        security_type: "trusted"
禁止使用扁平结构：{ "name": "...", "comment": "..." }（虽然某些端点接受，但不保证）

### 2. 不存在资源的响应状态码是 400，不是 404
SonicOS 对按 name/uuid 查询不存在的资源，返回 HTTP 400（错误码 E_NO_MATCH），而非 404。
因此所有"查询不存在资源"的负向用例：
  expected_status: 400   ← 正确
  expected_status: 404   ← 错误，会导致测试 fail

### 3. GET by name/uuid 用例必须使用真实存在的资源
带路径参数的 GET 正向用例（如 /name/{NAME}、/uuid/{UUID}）：
- 必须使用真实存在的内置资源名称（如系统默认区域 LAN、WAN、DMZ 等）
- 不得使用虚构的 "abc123"、"test_zone"（这类在防火墙上不存在，GET 会返回 400）

### 4. reporting/* 端点响应为裸 list，无 status 包装
/api/sonicos/reporting/* 端点响应体是裸数组（list），没有 {"status": ...} 包装。
因此 reporting 端点的用例不能有 expected_fields.status.success（会 KeyError）。
reporting/name/{NAME} 有时忽略路径参数返回全量 list（HTTP 200），expected_status 应为 200。

### 5. POST payload 中 name 为空字符串会返回 400
负向测试时，发送 name 为空字符串的 payload 应使用资源数组包装，expected_status 为 400。

### 6. 必填字段不可省略
许多资源有类型字段（如 zones 的 security_type），POST 时若省略必填字段，SonicOS 返回 HTTP 500（E_ERROR）。
setup 和 POST 正向用例的 payload 必须包含资源的必填字段。
"""

_PROMPT_COVERAGE = """
## 覆盖要求（每个端点都必须生成用例）
- GET list 端点（路径不含参数）：至少 1 条正向用例，marks 含 parallel_safe，expected_fields 含 status.success: true（reporting/* 除外）
- GET by name/uuid 端点：至少 1 条正向用例，endpoint 使用内置已知资源名，marks 含 parallel_safe
- POST 端点：至少 1 条正向用例，payload 为资源数组且含必填字段，teardown 指向对应 DELETE
- PUT by name/uuid 端点：正向用例必须有 setup，payload 为资源数组，teardown 删除资源
- PUT collection 端点：至少 1 条正向用例，操作内置资源，teardown 为 null
- PATCH by name/uuid 端点：同 PUT by name/uuid
- PATCH collection 端点：同 PUT collection
- DELETE by name/uuid 端点：正向用例必须有 setup，teardown 为 null
- 每组至少 2 条负向用例：400（非法 payload 含空 name）和 400（操作不存在资源，无 setup）

## 输出要求
直接输出 YAML，不加任何解释、代码块标记（```）、开头结尾说明。
必须输出完整 YAML，不得中途截断。"""

# ── Knowledge-base-aware system prompt builder ────────────────────────────────

# Legacy alias kept so any direct callers of _SYSTEM_PROMPT_BASE still work
_SYSTEM_PROMPT_BASE = _PROMPT_FORMAT + _PROMPT_RULES_FALLBACK
_SYSTEM_PROMPT = _SYSTEM_PROMPT_BASE
_SYSTEM_PROMPT_RULES = _PROMPT_COVERAGE


def build_system_prompt(kb_entries=None) -> str:
    """Build the system prompt, optionally replacing hardcoded rules with DB knowledge entries.

    When kb_entries is provided and non-empty, the DB entries fully replace the
    hardcoded _PROMPT_RULES_FALLBACK section — no duplication.
    Falls back to _PROMPT_RULES_FALLBACK when kb_entries is None or empty.
    """
    if not kb_entries:
        return _PROMPT_FORMAT + _PROMPT_RULES_FALLBACK + _PROMPT_COVERAGE

    kb_lines = ["\n## SonicOS API 实际行为规律（来自知识库，必须遵守）\n"]
    for e in kb_entries:
        if hasattr(e, "title"):
            title, content = e.title, e.content
        else:
            title, content = e.get("title", ""), e.get("content", "")
        kb_lines.append(f"### {title}\n{content}\n")

    # Format spec + DB rules (replaces hardcoded fallback) + coverage requirements
    return _PROMPT_FORMAT + "\n".join(kb_lines) + _PROMPT_COVERAGE


# ── Token budget ──────────────────────────────────────────────────────────────

def _calc_max_tokens(n: int) -> int:
    """
    Budget: each endpoint generates ~3 cases, each case ~130 tokens.
    Add 500 token fixed overhead.  Cap at 8192.
    """
    return min(8192, 500 + 280 * n)


# ── Validation ────────────────────────────────────────────────────────────────

def _needs_setup(case: dict) -> bool:
    """Return True when this case operates on a named resource that must be pre-created.

    Rules derived from zones debugging:
    - DELETE always needs setup (resource must exist before deletion).
    - PUT/PATCH needs setup only when the endpoint path contains a named-resource
      segment (/name/ or /uuid/ or template placeholders like {NAME}).
      Collection endpoints (no path params) operate on existing built-in resources
      and do NOT need setup.
    - Negative cases (marks contain 'negative') never need setup — they
      intentionally target non-existent resources.
    """
    method = case.get("method", "")
    marks = set(case.get("marks", []))
    if "negative" in marks:
        return False
    if method == "DELETE":
        return True
    if method in ("PUT", "PATCH"):
        endpoint = case.get("endpoint", "")
        import re
        if re.search(r'\{[A-Za-z_]+\}|/name/|/uuid/|/id/', endpoint):
            return True
    return False


def validate_case(case_id: str, case: dict) -> list:
    errors = []
    if case.get("id") != case_id:
        errors.append(f"id '{case.get('id')}' != key '{case_id}'")
    for f in REQUIRED_FIELDS:
        if f not in case:
            errors.append(f"缺少必填字段: {f}")
    if not isinstance(case.get("steps"), list):
        errors.append("steps 必须是列表")
    invalid_marks = set(case.get("marks", [])) - VALID_MARKS
    if invalid_marks:
        errors.append(f"非法 marks: {invalid_marks}")
    if "payload" in case and case["payload"] is None:
        errors.append("payload 不能为 null，无 payload 时整行省略")
    method = case.get("method", "")
    marks = set(case.get("marks", []))
    if method in ("POST", "PUT", "PATCH") and "payload" not in case and "negative" not in marks:
        errors.append(f"method={method} 正向用例必须包含 payload 字段")
    # setup validation
    if _needs_setup(case):
        setup = case.get("setup")
        if not setup:
            errors.append(f"method={method} 操作具名资源，必须包含 setup 字段（先 POST 创建资源）")
        elif not isinstance(setup, dict):
            errors.append("setup 必须是映射（包含 method/endpoint/payload）")
        else:
            if setup.get("method", "").upper() != "POST":
                errors.append("setup.method 必须为 POST")
            if not setup.get("endpoint"):
                errors.append("setup.endpoint 不能为空")
    return errors


# ── AI call with network retry ────────────────────────────────────────────────

def _strip_fences(raw: str) -> str:
    lines = raw.strip().splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].startswith("```"):
        lines = lines[:-1]
    return "\n".join(lines).strip()


def _call_ai(user_msg: str, max_tokens: int, net_retries: int = 3, kb_entries=None) -> str:
    """Call the active AI provider and return stripped YAML.

    Retries up to net_retries times on network-level errors (SSL EOF,
    connection reset, timeout) with exponential back-off.
    kb_entries: optional list of KnowledgeEntry objects to inject into system prompt.
    """
    cfg = _ai_config()
    messages = [
        {"role": "system", "content": build_system_prompt(kb_entries)},
        {"role": "user", "content": user_msg},
    ]

    last_exc = None
    for attempt in range(net_retries):
        try:
            if cfg["provider"] == "deepseek":
                import httpx
                base = cfg["base_url"] or "https://api.deepseek.com"
                resp = httpx.post(
                    f"{base}/chat/completions",
                    json={
                        "model": cfg["model"],
                        "messages": messages,
                        "max_tokens": max_tokens,
                        "temperature": 0,
                    },
                    headers={
                        "Authorization": f"Bearer {cfg['api_key']}",
                        "Content-Type": "application/json",
                    },
                    timeout=180,
                )
                resp.raise_for_status()
                raw = resp.json()["choices"][0]["message"]["content"] or ""
            else:
                from zhipuai import ZhipuAI
                client = ZhipuAI(api_key=cfg["api_key"])
                resp = client.chat.completions.create(
                    model=cfg["model"],
                    messages=messages,
                    max_tokens=max_tokens,
                    temperature=0,
                )
                raw = resp.choices[0].message.content or ""

            return _strip_fences(raw)

        except Exception as exc:
            last_exc = exc
            # Only retry on network-level errors, not auth/rate-limit
            err_str = str(exc).lower()
            is_network_err = any(kw in err_str for kw in (
                "ssl", "eof", "connect", "timeout", "reset", "broken pipe",
                "connection", "network",
            ))
            if not is_network_err or attempt >= net_retries - 1:
                raise
            wait = 2 ** attempt  # 1s, 2s, 4s
            time.sleep(wait)

    raise last_exc  # should not reach here


# ── Grouped generation ────────────────────────────────────────────────────────

def _build_group_prompt(module: str, group_name: str, group_endpoints: list,
                        few_shot: str, error_feedback: str = "") -> str:
    n = len(group_endpoints)
    endpoints_json = json.dumps(group_endpoints, ensure_ascii=False, indent=2)

    feedback_section = ""
    if error_feedback:
        feedback_section = (
            f"\n## 上次生成存在以下错误，本次必须修正\n"
            f"{error_feedback}\n"
        )

    return (
        f"## 目标模块: {module}  子资源: {group_name}（共 {n} 个端点）\n\n"
        f"## 端点列表\n```json\n{endpoints_json}\n```\n\n"
        f"## 参考示例（严格按此格式）\n{few_shot}\n"
        f"{feedback_section}"
        f"## 用例覆盖要求\n"
        f"必须为上方列出的【每一个】端点生成测试用例（不得遗漏）:\n"
        f"- 每条用例必须有 endpoint 字段（完整路径，以 /api/sonicos/ 开头）\n"
        f"- GET list 端点（无路径参数）：至少 1 条正向用例，marks 含 parallel_safe\n"
        f"- GET by name/uuid 端点：使用真实存在的内置资源名（如 LAN/WAN/DMZ），不用虚构名\n"
        f"- POST 端点：payload 使用资源数组包装，含必填字段，teardown 指向对应 DELETE\n"
        f"- PUT/PATCH by name/uuid 端点：必须有 setup（先 POST 创建资源），teardown 删除资源\n"
        f"- PUT/PATCH collection 端点（路径无 /name/ /uuid/）：操作内置资源，无需 setup，teardown 为 null\n"
        f"- DELETE 端点：必须有 setup（先 POST 创建资源），teardown 为 null\n"
        f"- 带路径参数的端点：endpoint 直接写入真实值（如 /name/test_resource），不用占位符\n"
        f"- 负向用例至少 2 条：400（空 name payload）、400（操作不存在资源，expected_status: 400 而非 404）\n"
        f"- reporting/* 端点：响应为裸 list，不加 expected_fields.status.success\n"
        f"- teardown.endpoint 以 /sonicos/ 开头（去掉 /api 前缀）\n"
        f"- case_id 必须以 {group_name}_ 开头，确保全局唯一\n"
        f"- 所有字符串值禁止跨行，initial/title/result 必须单行\n"
    )


def _gen_group(
    module: str,
    group_name: str,
    group_endpoints: list,
    few_shot: Optional[str],
    max_retries: int,
    on_log: Optional[Callable],
    kb_entries=None,
) -> tuple:
    """Generate cases for a single sub-resource group.
    Returns (cases_dict, warnings_list).
    """
    import yaml as _yaml

    def _log(level, msg):
        if on_log:
            on_log(level, msg)

    n = len(group_endpoints)
    max_tokens = _calc_max_tokens(n)
    shot = few_shot or _DEFAULT_SHOT

    cases_dict = {}
    warnings = []
    error_feedback = ""  # injected into retry prompt

    for attempt in range(max_retries + 1):
        _log("INFO", f"  [{group_name}] 生成中（第 {attempt + 1} 次，max_tokens={max_tokens}）...")

        user_msg = _build_group_prompt(module, group_name, group_endpoints, shot, error_feedback)

        try:
            yaml_str = _call_ai(user_msg, max_tokens, kb_entries=kb_entries)
        except Exception as e:
            _log("ERROR", f"  [{group_name}] AI 调用失败: {e}")
            # Network error — do not retry further (already retried inside _call_ai)
            return {}, [str(e)]

        warnings = []
        parsed = None
        try:
            parsed = _yaml.safe_load(yaml_str)
            if not isinstance(parsed, dict):
                warnings.append(f"[{group_name}] YAML 顶层不是映射，实际类型: {type(parsed).__name__}")
                parsed = None
            else:
                for case_id, case in list(parsed.items()):
                    if not isinstance(case, dict):
                        warnings.append(f"[{group_name}] {case_id}: 用例值不是映射（是 {type(case).__name__}）")
                        continue
                    for err in validate_case(case_id, case):
                        warnings.append(f"[{group_name}] {case_id}: {err}")
                if not warnings:
                    cases_dict = parsed
        except Exception as e:
            warnings.append(f"[{group_name}] YAML 解析失败: {e}")
            parsed = None

        if not warnings:
            _log("INFO", f"  [{group_name}] 生成成功，{len(cases_dict)} 条用例")
            break
        else:
            is_last = attempt >= max_retries
            _log("WARN", f"  [{group_name}] 校验发现 {len(warnings)} 个问题，"
                         f"{'返回带警告结果' if is_last else '注入错误反馈后重试...'}")
            # Build feedback for next retry
            error_feedback = "\n".join(f"- {w}" for w in warnings[:8])  # cap at 8 errors
            if is_last and parsed and isinstance(parsed, dict):
                cases_dict = {k: v for k, v in parsed.items() if isinstance(v, dict)}

    return cases_dict, warnings


# ── Main entry point ──────────────────────────────────────────────────────────

def _group_by_subresource(endpoints: list) -> dict:
    """Group endpoints by the first meaningful sub-resource path segment."""
    groups: dict[str, list] = {}
    for ep in endpoints:
        path: str = ep.get("endpoint", "")
        parts = [p for p in path.split("/") if p and p not in ("api", "sonicos")]
        if not parts:
            key = "misc"
        elif parts[0] == "reporting" and len(parts) > 1:
            key = "reporting_" + parts[1].replace("-", "_")
        else:
            key = parts[0].replace("-", "_")
        groups.setdefault(key, []).append(ep)
    return groups


def generate_cases(
    module: str,
    endpoints: list,
    few_shot: Optional[str] = None,
    on_log: Optional[Callable] = None,
    max_retries: int = 2,
    group_threshold: int = GROUP_THRESHOLD,
    kb_entries=None,
) -> tuple:
    """Generate YAML test cases for the given endpoints.

    Returns (yaml_str, validation_warnings).
    """
    import yaml as _yaml

    def _log(level, msg):
        if on_log:
            on_log(level, msg)

    cfg = _ai_config()
    if not cfg["api_key"]:
        _log("ERROR", "AI API Key 未配置")
        return "", ["AI API Key 未配置，请在 Settings > AI API 中配置"]

    if len(endpoints) <= group_threshold:
        return _generate_single(module, endpoints, few_shot, on_log, max_retries, kb_entries=kb_entries)

    # ── Grouped mode ──────────────────────────────────────────────────────────
    groups = _group_by_subresource(endpoints)
    _log("INFO", f"端点总数 {len(endpoints)}，分为 {len(groups)} 个子资源组: "
                 f"{', '.join(f'{k}({len(v)})' for k, v in groups.items())}")

    merged: dict = {}
    all_warnings: list = []
    total_groups = len(groups)

    for idx, (group_name, group_eps) in enumerate(groups.items(), 1):
        _log("INFO", f"[{idx}/{total_groups}] 正在生成子资源: {group_name} ({len(group_eps)} 个端点)...")
        cases, warnings = _gen_group(
            module, group_name, group_eps, few_shot, max_retries, on_log, kb_entries=kb_entries
        )
        all_warnings.extend(warnings)

        for key, val in cases.items():
            if key in merged:
                new_key = f"{group_name}_{key}"
                merged[new_key] = val
                if isinstance(val, dict):
                    val["id"] = new_key
            else:
                merged[key] = val

    total_cases = len(merged)
    _log("INFO", f"所有子资源生成完毕，合计 {total_cases} 条用例，"
                 f"{len(all_warnings)} 个校验警告")

    if not merged:
        return "", all_warnings

    yaml_str = _yaml.dump(merged, allow_unicode=True, default_flow_style=False, sort_keys=False)
    return yaml_str, all_warnings


def _generate_single(
    module: str,
    endpoints: list,
    few_shot: Optional[str],
    on_log: Optional[Callable],
    max_retries: int,
    kb_entries=None,
) -> tuple:
    """Single-call generation for small modules (≤ GROUP_THRESHOLD endpoints)."""
    import yaml as _yaml

    def _log(level, msg):
        if on_log:
            on_log(level, msg)

    n = len(endpoints)
    max_tokens = _calc_max_tokens(n)
    endpoints_json = json.dumps(endpoints, ensure_ascii=False, indent=2)
    shot = few_shot or _DEFAULT_SHOT
    error_feedback = ""

    yaml_str = ""
    warnings = []

    for attempt in range(max_retries + 1):
        feedback_section = (
            f"\n## 上次生成存在以下错误，本次必须修正\n{error_feedback}\n"
            if error_feedback else ""
        )
        user_msg = (
            f"## 目标模块: {module}\n\n"
            f"## 端点列表\n```json\n{endpoints_json}\n```\n\n"
            f"## 参考示例（严格按此格式）\n{shot}\n"
            f"{feedback_section}"
            f"## 用例覆盖要求\n"
            f"- GET 端点：至少 1 条正向用例，marks 含 parallel_safe\n"
            f"- POST 端点：至少 1 条正向用例，payload 含核心字段，teardown 指向对应 DELETE\n"
            f"- PUT/PATCH 端点（操作具名资源）：正向用例必须有 setup（先 POST 创建资源），payload 含修改字段，teardown 删除资源\n"
            f"- DELETE 端点：正向用例必须有 setup（先 POST 创建资源），teardown 为 null\n"
            f"- 带路径参数的端点：参数填真实示例值\n"
            f"- 负向用例至少 2 条（400 非法参数、404 不存在资源），负向用例不需要 setup\n"
        )

        _log("INFO", f"调用 AI 生成 YAML（第 {attempt + 1} 次，max_tokens={max_tokens}）...")
        try:
            yaml_str = _call_ai(user_msg, max_tokens, kb_entries=kb_entries)
        except Exception as e:
            _log("ERROR", f"AI 调用失败: {e}")
            return "", [str(e)]

        warnings = []
        parsed = None
        try:
            parsed = _yaml.safe_load(yaml_str)
            if not isinstance(parsed, dict):
                warnings.append("YAML 顶层不是映射")
            else:
                for case_id, case in parsed.items():
                    if not isinstance(case, dict):
                        warnings.append(f"{case_id}: 用例不是映射")
                        continue
                    for err in validate_case(case_id, case):
                        warnings.append(f"{case_id}: {err}")
                if not warnings:
                    pass  # yaml_str already set
        except Exception as e:
            warnings.append(f"YAML 解析失败: {e}")

        if not warnings:
            _log("INFO", f"生成成功，共 {len(parsed)} 条用例，无校验警告")
            break
        else:
            is_last = attempt >= max_retries
            _log("WARN", f"校验发现 {len(warnings)} 个问题，"
                         f"{'返回带警告结果' if is_last else '注入错误反馈后重试...'}")
            error_feedback = "\n".join(f"- {w}" for w in warnings[:8])

    return yaml_str, warnings


if __name__ == "__main__":
    import argparse
    import json as _json

    parser = argparse.ArgumentParser(description="Generate YAML test cases from endpoints JSON")
    parser.add_argument("--module", required=True)
    parser.add_argument("--endpoints-file", required=True, help="JSON file with endpoint list")
    parser.add_argument("--out", help="Output YAML file (default: stdout)")
    parser.add_argument("--group-threshold", type=int, default=GROUP_THRESHOLD)
    args = parser.parse_args()

    with open(args.endpoints_file) as f:
        endpoints = _json.load(f)

    def cli_log(level, msg):
        print(f"[{level}] {msg}", file=sys.stderr)

    yaml_str, warnings = generate_cases(
        args.module, endpoints, on_log=cli_log,
        group_threshold=args.group_threshold,
    )
    if warnings:
        for w in warnings:
            print(f"[WARN] {w}", file=sys.stderr)

    if args.out:
        with open(args.out, "w") as f:
            f.write(yaml_str)
    else:
        print(yaml_str)
