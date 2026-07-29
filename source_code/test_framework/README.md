# test_framework — SonicOS 防火墙自动化测试框架

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/)
[![Pytest](https://img.shields.io/badge/Pytest-8.0+-green.svg)](https://pytest.org/)
[![Allure](https://img.shields.io/badge/Allure-2.13+-purple.svg)](https://allurereport.org/)

## 项目概述

基于 Pytest 的模块化测试框架，针对 SonicWall 防火墙设备。支持 API、CLI、Functional、UI 四种测试类型，采用 YAML 数据驱动架构，单条用例添加只需编辑 YAML 文件，无需修改 Python 代码。

### 核心特性

- **数据驱动**: 测试用例（payload + testplan）全部存放于 YAML 文件，Python 测试文件只定义结构
- **共享资源库**: `src/firewall/resources/` 封装所有资源 CRUD，供 API/CLI/Functional/UI 四层复用
- **自动 teardown**: `TeardownRegistry` 函数级清理注册器，防止用例污染防火墙状态
- **testplan 内嵌**: 每条 YAML 用例包含 title/initial/steps/result，执行前优先打印到终端日志
- **并行安全**: 通过 `xdist_group` 按资源类型分组，不同资源类型并行，同类型串行
- **重试机制**: `_request` 自动重试 429/503，`post_pending_config` 失败时抛出异常而非静默返回

---

## 项目结构

```
test_framework/
├── conftest.py                    # session fixtures: sonicos_api, auth_token, fw, cli_client
├── pytest.ini                     # markers、addopts、testpaths
├── requirements.txt
├── .env                           # 防火墙连接信息（不提交）
├── doc/                           # 设计文档归档
│
├── src/
│   ├── core/utils/
│   │   ├── config.py              # 读取 .env 的 Config 类
│   │   ├── api_client.py          # 通用 HTTP 客户端
│   │   ├── cli_client.py          # netmiko SSH 客户端
│   │   └── logger.py              # 日志封装
│   └── firewall/
│       ├── sonicos_api.py         # SonicOSAPI：login/logout/heartbeat/_request
│       ├── sonicos_cli.py         # SonicOSCLI：SSH 命令封装
│       └── resources/             # 资源 CRUD 库（所有测试层共用）
│           ├── base.py            # BaseResource：list/get/create/update/delete/ensure_*
│           ├── interfaces.py
│           ├── access_rules.py
│           ├── address_objects.py
│           ├── address_groups.py
│           ├── zones.py
│           ├── nat_policies.py
│           ├── services.py
│           ├── dhcp.py
│           ├── routing.py
│           ├── vpn.py
│           ├── dns.py
│           ├── system.py
│           ├── users.py
│           └── __init__.py        # FirewallResources 聚合对象
│
└── tests/
    ├── api/
    │   ├── conftest.py            # teardown_registry (function)、keepalive (module autouse)
    │   ├── bin/
    │   │   └── api_helpers.py     # APIHelpers、BaseAPITest、CRUDBaseTest、TeardownRegistry、load_cases
    │   ├── data/                  # YAML 用例数据（单一真相来源）
    │   │   ├── interfaces/ipv4_cases.yaml
    │   │   ├── access_rules/ipv4_cases.yaml
    │   │   ├── address_objects/cases.yaml
    │   │   ├── address_groups/cases.yaml
    │   │   ├── zones/cases.yaml
    │   │   ├── nat_policies/cases.yaml
    │   │   ├── services/cases.yaml
    │   │   ├── dhcp/cases.yaml
    │   │   ├── routing/cases.yaml
    │   │   ├── vpn/cases.yaml
    │   │   ├── dns/cases.yaml
    │   │   ├── system/cases.yaml
    │   │   └── users/cases.yaml
    │   ├── interfaces/test_ipv4_interfaces.py
    │   ├── access_rules/
    │   │   ├── conftest.py        # 模块级前置条件 fixture
    │   │   └── test_ipv4_rules.py
    │   ├── address_objects/test_address_objects.py
    │   ├── address_groups/test_address_groups.py
    │   ├── zones/test_zones.py
    │   ├── nat_policies/test_nat.py
    │   ├── services/test_services.py
    │   ├── dhcp/test_dhcp.py
    │   ├── routing/test_routing.py
    │   ├── vpn/test_vpn.py
    │   ├── dns/test_dns.py
    │   ├── system/test_system.py
    │   └── users/test_users.py
    ├── cli/
    │   ├── bin/cli_helpers.py
    │   ├── testplan/
    │   └── test_interface_config.py
    ├── functional/
    │   ├── bin/functional_helpers.py   # 继承 APIHelpers，新增 execute_ssh_command
    │   ├── testplan/
    │   └── test_access_rules.py
    └── ui/
        ├── bin/                        # BasePage / LoginPage / InterfacePage / FWPage
        ├── testplan/
        └── test_interface_page.py
```

---

## 环境配置

编辑 `.env`，填入实际防火墙地址和凭据：

```bash
FIREWALL_HOST=10.8.105.173
FIREWALL_USERNAME=admin
FIREWALL_PASSWORD=password2
FIREWALL_API_PORT=443
FIREWALL_SSH_PORT=22

API_BASE_URL=https://10.8.105.173:443/api
API_TIMEOUT=30

LAN_HOST=10.8.106.11
LAN_USERNAME=root
LAN_PASSWORD=password
WAN_HOST=10.8.2.217
```

---

## 运行测试

### 基本用法

```bash
# 单个功能模块
pytest tests/api/interfaces/ -v -s

# 整个 API 层
pytest tests/api/ -v

# 按 marker 筛选
pytest tests/api/ -m smoke          # smoke 用例（~20条，快速验证）
pytest tests/api/ -m "regression and not slow"
pytest tests/api/ -m negative       # 负向用例
pytest tests/api/ -m interfaces     # 仅接口相关
```

### 并行执行

```bash
# 按资源类型分组并行（xdist_group），不同资源类型同时跑
pytest tests/api/ -n 8

# 只运行读操作（parallel_safe），完全并行无冲突
pytest tests/api/ -m parallel_safe -n auto
```

### 生成报告

```bash
# 生成 Allure 数据并启动服务
pytest tests/api/ --alluredir=reports/allure
allure serve reports/allure

# 生成静态 HTML
allure generate reports/allure -o reports/html/allure --clean
```

---

## 添加新测试用例

**只需在对应 YAML 文件中追加一个条目，无需改动任何 Python 文件。**

每条用例包含两部分：**testplan**（人类可读，执行前打印到日志）和 **execution spec**（机器执行）。

```yaml
# tests/api/data/access_rules/ipv4_cases.yaml

create_allow_lan_to_wan:
  # ── Testplan ────────────────────────────────
  id: "create_allow_lan_to_wan"
  title: "创建允许 LAN→WAN 访问规则"
  initial: "防火墙已启动，TEST_ALLOW_LAN_WAN 规则不存在"
  steps:
    - "发送 POST 请求创建允许 LAN→WAN 的访问规则"
    - "验证响应状态码为 200 且 status.success 为 true"
    - "提交待处理配置 (post_pending_config)"
  result: "规则创建成功，配置已提交"
  # ── Execution spec ──────────────────────────
  marks: [smoke, regression, access_rules]
  method: "POST"
  payload:
    access_rules:
      - ipv4:
          name: "TEST_ALLOW_LAN_WAN"
          action: "allow"
          enable: true
          from: "LAN"
          to: "WAN"
          source:
            address: {any: true}
            port: {any: true}
          destination:
            address: {any: true}
          service: {any: true}
  expected_status: 200
  expected_fields:
    status.success: true
  teardown:
    method: "DELETE"
    endpoint: "/sonicos/access-rules/ipv4/name/TEST_ALLOW_LAN_WAN"
```

### YAML 字段说明

| 字段 | 必填 | 说明 |
|------|------|------|
| `id` | 是 | pytest 参数化 ID，需唯一 |
| `title` | 推荐 | 用例标题，打印到日志 |
| `initial` | 推荐 | 前置条件描述 |
| `steps` | 推荐 | 步骤列表，每步包裹 `allure.step` |
| `result` | 推荐 | 预期结果描述 |
| `marks` | 是 | pytest marker 列表 |
| `method` | 是 | HTTP 方法：GET/POST/PUT/DELETE |
| `payload` | 否 | 请求体，GET 可省略 |
| `name` | PUT/DELETE 必填 | 资源名称，用于构造 URL |
| `expected_status` | 否 | 默认 200 |
| `expected_fields` | 否 | 响应字段断言，支持点路径 |
| `teardown` | 否 | 清理操作，null 表示无需清理 |

---

## 资源库使用（跨测试层）

`fw` fixture（session 级）在所有测试层可用，提供统一的资源操作接口：

```python
# API 层：直接测试资源操作
def test_case(self, case, fw, teardown_registry):
    self.execute_case(fw.access_rules, case, teardown_registry)

# CLI 层：CLI 操作后通过 API 验证状态
def test_configure_x2_via_cli(self, sonicos_cli, fw):
    pre = fw.interfaces.get("X2")                  # 记录原始状态
    sonicos_cli.execute_config([...])               # CLI 变更
    result = fw.interfaces.get("X2")               # API 验证
    assert result["ip_assignment"]["mode"]["static"]["ip"] == "12.12.1.168"
    fw.interfaces.update("X2", {"interfaces": [{"ipv4": pre}]})  # 还原

# Functional 层：用 fixture 预置数据，测试只关注业务逻辑
@pytest.fixture(scope="module")
def acl_rule(fw):
    fw.access_rules.ensure_exists(ACL_PAYLOAD, name="auto_rules_01")
    yield
    fw.access_rules.ensure_absent("auto_rules_01")

# UI 层：预置数据后测试界面展示
@pytest.fixture
def test_host(fw):
    fw.address_objects.ensure_exists(HOST_PAYLOAD, name="test_host_ui_01")
    yield
    fw.address_objects.ensure_absent("test_host_ui_01")
```

可用资源对象：

| 属性 | 资源类型 |
|------|----------|
| `fw.interfaces` | IPv4 接口 |
| `fw.access_rules` | 访问控制规则 |
| `fw.address_objects` | 地址对象 |
| `fw.address_groups` | 地址组 |
| `fw.zones` | 安全区域 |
| `fw.nat` | NAT 策略 |
| `fw.services` | 服务对象 |
| `fw.dhcp` | DHCP 作用域 |
| `fw.routing` | 静态路由 |
| `fw.vpn` | VPN 策略 |
| `fw.dns` | DNS 配置 |
| `fw.system` | 系统设置 |
| `fw.users` | 本地用户 |

---

## Marker 体系

```bash
# 测试层
-m api          # API 测试
-m cli          # CLI 测试
-m functional   # 功能测试
-m ui           # UI 测试

# 运行级别
-m smoke        # 冒烟（每个功能最小验证集）
-m regression   # 回归（完整用例集）
-m negative     # 负向（错误路径）
-m slow         # 慢速（VPN/路由等耗时用例）
-m parallel_safe # 只读，可完全并行

# 功能模块
-m interfaces   -m access_rules  -m nat
-m zones        -m address_objects -m address_groups
-m services     -m vpn           -m routing
-m dhcp         -m dns           -m system   -m users
```

---

## 故障排除

**SSL 警告**：正常现象，已在代码中禁用证书验证（`verify=False`）。

**API 429/503**：框架自动重试最多 3 次，指数退避 2s/4s/8s。

**post_pending_config 失败**：会抛出 `RuntimeError`，测试标记为 ERROR 而非 PASS，防止配置静默丢失。

**token 过期**：`keepalive` fixture（module 级 autouse）在每个模块开始时自动发送心跳，长时间运行无需担心。

```bash
# 常用调试命令
pytest tests/api/interfaces/ -v -s          # 显示 testplan 打印输出
pytest tests/api/ --collect-only -q         # 查看收集的用例列表
pytest tests/api/ -m smoke -x              # 遇到首个失败立即停止
pytest tests/api/ --lf                     # 只重跑上次失败的用例
```

---

## 文档

- [doc/DEPLOYMENT_GUIDE.md](doc/DEPLOYMENT_GUIDE.md) — 环境部署步骤
- [doc/Pytest_Playwright_CI_Framework_Design.md](doc/Pytest_Playwright_CI_Framework_Design.md) — 框架设计文档
