# SonicAutoX — 网络自动化测试平台

> 基于 FastAPI + React + Pytest 的全栈网络设备自动化测试平台，支持 SonicWall 防火墙自动化测试，集成 AI 对话生成测试用例与远程 Worker 执行。

---

## 目录

- [1. 项目概述](#1-项目概述)
- [2. 架构概览](#2-架构概览)
- [3. 快速开始](#3-快速开始)
- [4. 核心功能详解](#4-核心功能详解)
  - [4.1 Firewall API 自动化流水线](#41-firewall-api-自动化流水线)
  - [4.2 Automation Chat 生成 API Case](#42-automation-chat-生成-api-case)
  - [4.3 Worker 远程执行机制](#43-worker-远程执行机制)
  - [4.4 AI 自动调试（Auto-Debug）](#44-ai-自动调试auto-debug)
- [5. 项目目录结构](#5-项目目录结构)
- [6. 后端 API 模块说明](#6-后端-api-模块说明)
- [7. 前端页面说明](#7-前端页面说明)
- [8. test_framework 测试框架](#8-test_framework-测试框架)
- [9. MCP Server（可选）](#9-mcp-server可选)
- [10. 环境变量配置](#10-环境变量配置)
- [11. 常见问题](#11-常见问题)

---
<img width="1428" height="931" alt="image" src="https://github.com/user-attachments/assets/24865471-f78f-418d-8c53-b61ed45a8eb1" />
<img width="1430" height="980" alt="Image" src="https://github.com/user-attachments/assets/672c58a0-5084-4f61-a932-fed055a3ed88" />
<img width="1430" height="980" alt="Image" src="https://github.com/user-attachments/assets/738ef999-b886-4795-901c-efccaf5eda8a" />
<img width="1430" height="980" alt="Image" src="https://github.com/user-attachments/assets/b5f1711e-f8dd-47ea-bdf4-1042a6d948e0" />

## 1. 项目概述

SonicAutoX 是一个网络自动化平台，主要用于管理 SonicWall 防火墙、交换机、路由器等网络设备，核心能力包括：

- **设备管理**：统一管理所有网络设备(Node)，支持按节点类型区分防火墙/交换机/路由器/服务器
- **测试平台(Testbed)**：将多台设备组织为测试拓扑，管理环境变量和凭据
- **自动化测试**：内置完整的 Pytest 测试框架，支持 API/CLI/Functional/UI 四种测试类型
- **Firewall API 流水线**：捕获(Capture) → 生成(Generate) → 同步(Sync) 三步将防火墙 API 自动转化为测试用例
- **AI 对话生成**：通过 Automation Chat 用自然语言描述需求，AI 生成完整测试套件
- **远程 Worker**：通过 SSH 将测试代码推送到远程主机上的 Docker 容器中执行，结果回写数据库
- **AI 自动调试**：测试失败后 AI 读取失败日志 + 实时防火墙状态，自动修复 YAML 用例
- **VM 主机管理 / 容器管理 / Harbor 镜像仓库 / Git 仓库 / 文件同步 / 拓扑可视化** 等辅助功能

### 技术栈

| 层次 | 技术 |
|------|------|
| 后端框架 | FastAPI (Python 3.12+) |
| 前端框架 | React 18 + TypeScript + Vite + Tailwind CSS |
| 数据库 | PostgreSQL 15 (asyncpg + SQLAlchemy 2.0 + Alembic) |
| 消息队列 | RabbitMQ 3.13 (aio-pika) |
| 反向代理 | Nginx |
| AI 引擎 | 智谱 GLM-4-Flash / DeepSeek (可切换) |
| 远程执行 | asyncssh → Docker Container |
| 测试框架 | Pytest 9.x + Allure 报告 + YAML 数据驱动 |
| 认证 | JWT (python-jose HS256) + bcrypt |

---

## 2. 架构概览

```
                        ┌──────────────┐
                        │   Browser    │
                        └──────┬───────┘
                               │ :80
                        ┌──────┴───────┐
                        │    Nginx     │
                        │  :80 (proxy) │
                        └──┬──────┬────┘
              /api/*        │      │        /*
        ┌───────────────────┘      └───────────────────┐
        ▼                                               ▼
┌───────────────┐                             ┌───────────────┐
│   Backend     │                             │   Frontend    │
│ FastAPI :8000 │                             │  Vite :5173   │
│               │                             │               │
│ ┌───────────┐ │                             └───────────────┘
│ │PostgreSQL │ │
│ │  :5432    │ │       ┌──────────┐
│ └───────────┘ │       │ RabbitMQ │
│               │◄─────►│  :5672   │
│ ┌───────────┐ │       └────┬─────┘
│ │  Redis    │ │            │
│ │  :6379    │ │       ┌────┴─────────────┐
│ └───────────┘ │       │  Remote Worker   │
└───────┬───────┘       │  (10.8.106.158)  │
        │               │                   │
        │ SSH           │ ┌───────────────┐ │
        └───────────────┼►│ Docker:       │ │
                        │ │ linux-pytest  │ │
                        │ │   -worker     │ │
                        │ └───────────────┘ │
                        └───────────────────┘
```

### 请求路由 (Nginx)

| 路径 | 目标 | 说明 |
|------|------|------|
| `/api/v1/ai/*` | `backend:8000` | AI SSE 流式响应 (proxy_buffering off) |
| `/ws/*` | `backend:8000` | WebSocket SSH 终端 |
| `/api/*` | `backend:8000` | 所有 REST API |
| `/*` | `frontend:5173` | SPA + Vite HMR |

---

## 3. 快速开始

### 3.1 环境要求

- **Docker** & **Docker Compose** v2+
- 如果在内网环境，已预配置 Docker 镜像加速器 (`/etc/docker/daemon.json`)
1. 国内网络无法直接下载docker镜像，需要修改绑定host中获取docker的源地址
 
cat /etc/docker/daemon.json
{
  "registry-mirrors": [
     "https://docker.1ms.run",
     "https://docker.m.daocloud.io"
]
}
docker pull databricksdocs/pytest

### 3.2 启动所有服务

```bash
# 克隆项目
cd /sonicautox

# 首次启动（构建镜像 + 启动所有服务）
docker compose up --build -d

# 日常启动（不重建）
docker compose up -d

# 停止所有服务
docker compose down

# 完全重置（删除数据库数据）
docker compose down -v
```

### 3.3 创建管理员账户

```bash
docker compose exec backend python scripts/create_superuser.py <用户名> <密码>
# 示例:
docker compose exec backend python scripts/create_superuser.py admin Admin@123
```

### 3.4 访问

| 服务 | URL |
|------|-----|
| 主应用 (SPA) | `http://<服务器IP>:80` |
| API 文档 (OpenAPI) | `http://<服务器IP>:80/api/v1/openapi.json` |
| RabbitMQ 管理界面 | `http://<服务器IP>:15672` (guest/guest) |

### 3.5 常用开发命令

```bash
# 后端 — 在容器内执行命令
docker compose exec backend <cmd>
docker compose exec backend alembic upgrade head
docker compose exec backend alembic revision --autogenerate -m "说明"
docker compose exec backend pytest tests/ -v

# 前端 — 在宿主机开发（更快）
cd frontend
npm run dev        # 开发服务器 :5173
npm run build      # TypeScript 检查 + Vite 打包
npm run lint       # ESLint
```

---

## 4. 核心功能详解

### 4.1 Firewall API 自动化流水线

这是平台的**核心杀手功能**：自动从 SonicWall 防火墙捕获 API 端点 → AI 生成 YAML 测试用例 → 同步到 test_framework。

#### 4.1.1 整体流程

```
 ┌─────────┐      ┌─────────────┐      ┌──────────────────┐
 │ Capture │ ───► │  Generate   │ ───► │      Sync        │
 │ 端点捕获 │      │ AI 生成用例  │      │ 同步到 test_framework│
 └─────────┘      └─────────────┘      └──────────────────┘
```

#### 4.1.2 Step 1: Capture（端点捕获）

**作用**：连接到防火墙，枚举指定模块的 SonicOS REST API 端点，抓取请求/响应 data。

**实现**：
- 前端 `FirewallAPIPage.tsx` 选择防火墙节点和目标模块（interfaces/zones/access_rules 等 13 个模块）
- 后端 `fw_api.py` 通过 asyncssh 连接到防火墙，执行 `/sonicautox/backend/scripts/capture_api.py`
- 认证方式：Basic Auth + `POST /api/sonicos/auth` 获取 Bearer token
- 输出：JSON Lines SSE 流，实时推送捕获进度
- 结果：自动写入 `firewall_endpoints` 数据库表（按 method+endpoint 去重 upsert）

**支持的模块**（13 个）：
```
interfaces, access_rules, nat, zones, address_objects, address_groups,
services, vpn, routing, dns, dhcp, system, users
```

**API 端点**：
```
GET  /api/v1/fw-api/capture/stream?token=...&node_id=...&module=...
GET  /api/v1/fw-api/nodes          # 获取防火墙节点列表
GET  /api/v1/fw-api/testbeds       # 获取测试台列表
```

#### 4.1.3 Step 2: Generate（AI 生成用例）

**作用**：基于已捕获的端点数据，调用 AI（GLM-4-Flash / DeepSeek）生成 YAML 格式的测试用例。

**实现**：
- 后端 `fw_api.py` 加载指定模块的所有已捕获端点，传入 `gen_cases.py` 脚本
- `gen_cases.py` 将端点数据分批次发送给 AI，使用精心设计的 system prompt
- 支持 **分组生成**：当模块端点超过 12 个时，自动按子资源前缀分组并行生成
- **知识库注入**：从 `knowledge_entries` 表加载 SonicOS API 规则、YAML 格式规范、few-shot 示例
- 输出：SSE 实时流，最终生成完整的 `{module}_cases.yaml`，自动保存到数据库

**生成的 YAML case 格式示例**：
```yaml
zones_get_list:
  id: "zones_get_list"
  title: "获取所有 Zone 列表"
  initial: "防火墙正常运行"
  steps:
    - "发送 GET 请求到 /api/sonicos/zones"
    - "验证响应状态码为 200，status.success 为 true"
  result: "返回 Zone 列表"
  marks: [smoke, parallel_safe]
  method: "GET"
  endpoint: "/api/sonicos/zones"
  expected_status: 200
  expected_fields:
    status.success: true
```

**System Prompt 预览**：
```
GET  /api/v1/fw-api/system-prompt-preview?token=...
```
可用于查看当前 Knowledge Base 规则拼装后的完整 System Prompt。

#### 4.1.4 Step 3: Sync（同步到 test_framework）

**作用**：将生成的 YAML 推送到远程 Worker 主机的 `test_framework/tests/api/data/{module}/` 目录。

**实现**：
- 通过 asyncssh SFTP 将 YAML 内容写入远程宿主机的 test_framework 目录
- 同时可自动生成对应的 Python wrapper 文件（`test_{module}_ai.py`）
- 同步完成后，测试文件立即生效，可直接通过 Automation Chat 或 Debug 页面执行

**API 端点**：
```
POST /api/v1/fw-api/sync/stream?token=...
```

#### 4.1.5 端点 CRUD 管理

```
GET    /api/v1/fw-api/endpoints              # 列表（可按 module/platform 过滤）
POST   /api/v1/fw-api/endpoints              # 手动添加
POST   /api/v1/fw-api/endpoints/batch        # 批量 upsert
PUT    /api/v1/fw-api/endpoints/{id}         # 编辑
DELETE /api/v1/fw-api/endpoints/{id}         # 删除
```

---

### 4.2 Automation Chat 生成 API Case

这是平台的**第二核心功能**：通过 AI 对话（Automation Chat）用自然语言描述测试需求，AI 自动生成完整的测试套件，并可一键保存到 Worker 并执行。

#### 4.2.1 对话模式

AutomationPage 前端提供了两种交互方式：

| 模式 | 触发条件 | 行为 |
|------|---------|------|
| **引导模式** | 不带 `[测试类型: XXX]` 前缀 | AI 扮演助手角色，引导用户补全测试需求信息，不生成代码 |
| **生成模式** | 带 `[测试类型: API]` 或消息中包含 `/sonicos/` 路径 | AI 直接生成完整测试套件 |

#### 4.2.2 支持的测试类型

- **API** — 生成 YAML 数据驱动用例 + Python wrapper（框架模式）
- **CLI** — 生成 netmiko SSH CLI 测试
- **Functional** — 生成集成测试（跨设备连通性验证）
- **UI** — 生成 Playwright 浏览器自动化测试

#### 4.2.3 API 模式的生成流程

```
用户输入: "[测试类型: API] 配置 X3 接口为 LAN zone，IP 10.0.3.1/24"
         │
         ▼
┌────────────────────────────────────────────────┐
│ 后端 send_message()                             │
│                                                │
│ 1. 解析消息，检测到 [测试类型: API]               │
│ 2. 从 firewall_endpoints 表自动查找匹配的端点     │
│    (method, endpoint, request_body, status_code) │
│ 3. 从 knowledge_entries 加载 SonicOS API 规则    │
│ 4. 构建 system_prompt（含端点数据 + 规则 + 示例） │
│ 5. 调用 GLM-4-Flash 生成响应                     │
└────────────────────────────────────────────────┘
         │
         ▼
AI 生成输出（三部分）:
  1. 中文摘要（第一行）
  2. YAML cases: 至少 3 条（GET 正向/POST 正向/负向）
  3. Python wrapper: 固定模板，引用 YAML
  4. manifest.json: 元数据
```

**前端操作**（生成后）：
- **Save** — 将生成的文件通过 SSH 写入远程 test_framework 目录
- **Run on SSH** — 在 Worker 容器中执行 pytest，返回结果
- **Run via MQ** — 通过 RabbitMQ 派发任务到 Worker 队列

#### 4.2.4 关键 API 端点

```
# 对话管理
GET    /api/v1/automation/conversations
POST   /api/v1/automation/conversations
GET    /api/v1/automation/conversations/{id}
DELETE /api/v1/automation/conversations/{id}

# 消息（SSE 流式生成）
GET    /api/v1/automation/conversations/{id}/messages
POST   /api/v1/automation/conversations/{id}/messages?stream=true

# 保存到 Worker
POST   /api/v1/automation/messages/{id}/save-suite

# 执行测试
POST   /api/v1/automation/messages/{id}/run-ssh
POST   /api/v1/automation/messages/{id}/run-on-testbed

# 执行记录
GET    /api/v1/automation/conversations/{id}/executions
GET    /api/v1/automation/executions/{id}
```

---

### 4.3 Worker 远程执行机制

Worker 是运行在**独立远程主机**上的测试执行环境，平台通过 SSH 连接将测试代码推送到 Worker，在 Docker 容器中运行 Pytest。

#### 4.3.1 架构概览

```
┌────────────────────────────────────────────────────────────────┐
│                     SonicAutoX 主服务器                         │
│  Backend (FastAPI)                                             │
│    │                                                           │
│    │ asyncssh (SFTP + shell)                                   │
│    ▼                                                           │
│  ┌──────────────────────────────────────────────────┐         │
│  │          Worker 远程主机 (10.8.106.158)            │         │
│  │                                                  │         │
│  │  宿主机目录:                                      │         │
│  │  /home/test/sonicauto/                           │         │
│  │    ├── test_framework/     ← YAML + Python 测试   │         │
│  │    │   ├── .env            ← 防火墙连接信息        │         │
│  │    │   ├── conftest.py     ← fixtures            │         │
│  │    │   ├── src/firewall/   ← 防火墙客户端库        │         │
│  │    │   └── tests/api/      ← 测试用例             │         │
│  │    └── automation/         ← legacy 模式          │         │
│  │                                                  │         │
│  │  ┌──────────────────────────────┐               │         │
│  │  │  Docker: linux-pytest-worker │               │         │
│  │  │  - 挂载 /home/test/sonicauto │               │         │
│  │  │  - Python 3.12+             │               │         │
│  │  │  - Pytest 9.x               │               │         │
│  │  │  - requests / httpx         │               │         │
│  │  │  - netmiko / asyncssh       │               │         │
│  │  └──────────────────────────────┘               │         │
│  └──────────────────────────────────────────────────┘         │
└────────────────────────────────────────────────────────────────┘
```

#### 4.3.2 Worker 远程主机环境搭建

在远程主机（如 `10.8.106.158`）上执行以下步骤：

**Step 1: 创建目录结构**
```bash
mkdir -p /home/test/sonicauto/{test_framework,automation/_libs}
```

**Step 2: 部署 test_framework**
```bash
cd /home/test/sonicauto/test_framework

# 创建虚拟环境（可选，容器内已有 Python）
python3 -m venv .venv
source .venv/bin/activate

# 安装依赖
pip install -r requirements.txt
```

**Step 3: 创建 .env 配置文件**
```bash
# /home/test/sonicauto/test_framework/.env
FIREWALL_HOST=10.8.105.173
FIREWALL_USERNAME=admin
FIREWALL_PASSWORD=password2
FIREWALL_API_PORT=443
FIREWALL_SSH_PORT=22
LAN_HOST=10.8.106.11
LAN_USERNAME=root
LAN_PASSWORD=password
```

**Step 4: 创建 Docker 容器**
```bash
docker run -d --name linux-pytest-worker \
  --network host \
  -v /home/test/sonicauto:/home/test/sonicauto \
  -w /home/test/sonicauto/test_framework \
  python:3.12-slim \
  sleep infinity

# 在容器内安装测试依赖
docker exec linux-pytest-worker pip install \
  pytest requests httpx netmiko paramiko \
  pyyaml python-dotenv allure-pytest urllib3
```

**Step 5: 在主服务器配置 Worker 连接信息**

在 `docker-compose.yml` 中设置环境变量：
```yaml
backend:
  environment:
    WORKER_HOST: "10.8.106.158"          # Worker 主机 IP
    WORKER_SSH_USER: "root"              # SSH 用户名
    WORKER_SSH_PASS: "password"          # SSH 密码
    AUTOMATION_BASE_PATH: "/home/test/sonicauto/automation"
    WORKER_CONTAINER: "linux-pytest-worker"  # Docker 容器名
    TEST_FRAMEWORK_PATH: "/home/test/sonicauto/test_framework"
```

**Step 6: 确保 SSH 免密可达**
```bash
# 主服务器上测试连接
ssh root@10.8.106.158 "docker exec linux-pytest-worker python3 --version"
```

#### 4.3.3 两种执行模式

**模式 A: SSH 直接执行**
- 后端通过 asyncssh SSH 到 Worker 主机
- 执行 `docker exec linux-pytest-worker python3 -m pytest {test_file} -v --tb=short`
- 结果同步返回，写入 Execution 表
- 适用于：即时调试、单次运行

**模式 B: RabbitMQ 消息队列执行**
- Backend 发布任务到 RabbitMQ（按 Worker 的 network_zone 路由到不同队列）
- Worker 服务消费消息，在本地执行，结果通过 API 回写
- 每个 Worker 注册时声明 capabilities（os_type, frameworks, network_zone）
- 每 30s 发送心跳维持在线状态
- 适用于：批量执行、CI/CD 集成

#### 4.3.4 代码推送机制

```
前端 Click "Save" 按钮
  → POST /automation/messages/{id}/save-suite
    → 后端解析 Message.code (JSON 文件数组)
    → 通过 asyncssh SFTP 将文件写入 Worker 宿主机:
        • test_framework 模式: 写入 /home/test/sonicauto/test_framework/tests/api/{module}/
        • automation 模式: 写入 /home/test/sonicauto/automation/conv_{id}/
    → 自动注入 conftest.py（含 fw fixture、pytest markers）
    → 返回写入的文件列表
```

#### 4.3.5 Worker 注册 API

```
POST   /api/v1/automation/workers/register      # Worker 注册
POST   /api/v1/automation/workers/{id}/heartbeat # 心跳（每 30s）
POST   /api/v1/automation/workers/{id}/drain    # 进入排空模式
POST   /api/v1/automation/workers/{id}/results  # 上传执行结果
GET    /api/v1/automation/workers               # Worker 列表
GET    /api/v1/automation/workers/{id}/history  # Worker 执行历史
```

---

### 4.4 AI 自动调试（Auto-Debug）

当测试在 Worker 上执行失败后，平台提供 AI 驱动的自动调试能力：

**两种模式**：

| 模式 | 说明 |
|------|------|
| **Fix (最小修复)** | AI 分析失败日志 + 实时防火墙状态，输出最小 patch，只修改断言值等 |
| **Refactor (重构)** | AI 完整重写测试文件，改进代码质量和结构 |

**调试流程**：
```
1. 读取 Execution 的失败日志 (output)
2. SSH 到 Worker 容器中读取测试源文件 + 探测防火墙实时状态 (SonicOS API)
3. 将失败日志 + 源码 + 防火墙状态发送给 AI
4. AI 返回修复方案 (patches 或 fixed_code)
5. 前端展示 diff，用户可选择应用修复
6. 应用修复后通过 SFTP 写回 Worker，自动清除 __pycache__
```

**API 端点**：
```
POST /api/v1/automation/debug/troubleshoot   # AI 分析失败
POST /api/v1/automation/debug/apply-fix      # 应用修复
POST /api/v1/automation/debug/run-ssh        # 直接运行指定测试
GET  /api/v1/automation/debug/test-cases     # 列出 Worker 上所有测试文件
```

---

## 5. 项目目录结构

```
sonicautox/
├── docker-compose.yml           # 主服务编排
├── CLAUDE.md                    # Claude Code 开发指南
├── mcp_server_setup.md          # MCP Server 搭建文档
│
├── backend/                     # FastAPI 后端
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── alembic.ini
│   ├── alembic/                 # 数据库迁移
│   │   └── versions/
│   ├── scripts/                 # 独立脚本
│   │   ├── create_superuser.py  # 创建管理员
│   │   ├── capture_api.py       # 防火墙 API 捕获脚本
│   │   ├── gen_cases.py         # AI 用例生成脚本
│   │   └── seed_test_data.py    # 测试数据填充
│   └── app/
│       ├── main.py              # FastAPI 入口 + lifespan
│       ├── core/
│       │   ├── config.py        # pydantic-settings 配置
│       │   ├── database.py      # async SQLAlchemy 引擎
│       │   ├── security.py      # JWT + bcrypt
│       │   ├── ai_client.py     # AI 客户端 (GLM / DeepSeek)
│       │   └── rabbitmq.py      # RabbitMQ 发布/消费
│       ├── models/              # SQLAlchemy ORM
│       │   ├── user.py
│       │   ├── node.py          # 设备统一抽象
│       │   ├── testbed.py       # 测试台
│       │   ├── vmhost.py        # VM 主机
│       │   ├── container.py     # 容器
│       │   ├── firewall_api.py  # 防火墙端点
│       │   ├── automation.py    # 自动化(Conversation/Message/Script/Worker/Execution)
│       │   ├── test_cases.py    # 测试用例记录
│       │   └── ...
│       ├── api/v1/
│       │   ├── router.py        # API 路由汇总
│       │   ├── deps.py          # 依赖注入 (get_db, get_current_user)
│       │   ├── endpoints/       # 按模块分文件
│       │   │   ├── auth.py
│       │   │   ├── nodes.py
│       │   │   ├── testbeds.py
│       │   │   ├── vm_hosts.py
│       │   │   ├── containers.py
│       │   │   ├── automation.py    # ★ 核心：对话/Worker/执行
│       │   │   ├── fw_api.py        # ★ 核心：Capture/Generate/Sync
│       │   │   ├── test_cases.py
│       │   │   ├── settings.py
│       │   │   ├── topology.py
│       │   │   ├── ssh_terminal.py  # WebSocket 终端
│       │   │   ├── filesync.py
│       │   │   └── gitrepo.py
│       │   └── schemas/         # Pydantic 请求/响应模型
│       └── services/            # 业务逻辑层
│
├── frontend/                    # React 18 + Vite + TypeScript
│   ├── package.json
│   ├── vite.config.ts
│   ├── tailwind.config.js
│   └── src/
│       ├── App.tsx              # 路由定义
│       ├── main.tsx             # 入口
│       ├── api/
│       │   ├── client.ts        # HTTP 客户端 (JWT inject)
│       │   └── automation.ts    # Automation API 封装
│       ├── store/auth.ts        # Zustand 认证状态
│       ├── types/index.ts       # TypeScript 类型
│       ├── pages/
│       │   ├── FirewallAPIPage.tsx    # ★ Firewall API 流水线
│       │   ├── AutomationPage.tsx     # ★ AI 对话 + Worker 执行
│       │   ├── TestbedsPage.tsx       # 测试台管理
│       │   ├── HostsPage.tsx          # VM 主机管理
│       │   ├── ContainersPage.tsx     # 容器管理
│       │   └── ...
│       └── components/
│           ├── LogStreamPanel.tsx     # SSE 日志面板
│           ├── SshTerminalModal.tsx   # SSH Web 终端
│           └── layout/
│
├── nginx/
│   └── nginx.conf               # 反向代理配置
│
├── source_code/
│   ├── test_framework/          # ★ Pytest 测试框架
│   │   ├── conftest.py          # Session fixtures
│   │   ├── pytest.ini           # Markers / config
│   │   ├── requirements.txt
│   │   ├── .env                 # 防火墙连接信息
│   │   ├── QUICK_SETUP.sh       # 快速部署脚本
│   │   ├── doc/                 # 设计文档
│   │   ├── src/
│   │   │   ├── core/utils/      # APIClient, CLIClient, Config, Logger
│   │   │   └── firewall/
│   │   │       ├── sonicos_api.py     # SonicOS API 封装
│   │   │       ├── sonicos_cli.py     # SonicOS CLI 封装
│   │   │       └── resources/        # 资源 CRUD (13 个模块)
│   │   └── tests/
│   │       ├── api/
│   │       │   ├── bin/api_helpers.py    # CRUDBaseTest, load_cases
│   │       │   ├── data/                 # YAML 用例数据
│   │       │   │   ├── interfaces/       #   (含 ai_cases.yaml)
│   │       │   │   ├── zones/            #   (含 ai_cases.yaml)
│   │       │   │   └── ...
│   │       │   └── interfaces/test_*.py  # Python 测试封装
│   │       ├── cli/
│   │       ├── functional/
│   │       └── ui/
│   └── bak_test_framework/      # 旧版测试框架（备份）
│
└── scripts/
    └── dev.sh                   # 开发辅助脚本
```

---

## 6. 后端 API 模块说明

### 6.1 路由汇总 (`app/api/v1/router.py`)

```python
api_router.include_router(auth.router,        tags=["auth"])
api_router.include_router(nodes.router,       tags=["nodes"])
api_router.include_router(system.router,      tags=["system"])
api_router.include_router(vm_hosts.router,    tags=["vm-hosts"])
api_router.include_router(testbeds.router,    tags=["testbeds"])
api_router.include_router(containers.router,  tags=["containers"])
api_router.include_router(harbor.router,      tags=["harbor"])
api_router.include_router(automation.router,  tags=["automation"])   # ★
api_router.include_router(settings.router,    tags=["settings"])
api_router.include_router(topology.router,    tags=["topology"])
api_router.include_router(filesync.router,    tags=["filesync"])
api_router.include_router(gitrepo.router,     tags=["git"])
api_router.include_router(fw_api.router,      tags=["fw-api"])      # ★
api_router.include_router(test_cases.router,  tags=["test-cases"])
```

### 6.2 认证流程

1. `POST /api/v1/token` — OAuth2 form (`application/x-www-form-urlencoded`)，返回 JWT
2. JWT payload: `{sub: username, exp: timestamp, jti: token_id}`
3. 前端将 token 存 `localStorage["access_token"]`，每次请求自动注入 `Authorization: Bearer`
4. 支持 token 吊销（token blocklist via `jti` + Redis）

### 6.3 设备抽象 (Nodes)

所有网络设备统一存储在 `nodes` 表，通过 `node_type` 字段区分（firewall/switch/router/server），vendor 特定字段放在 `extra_data` JSON 列中。

---

## 7. 前端页面说明

| 路由 | 页面 | 功能 |
|------|------|------|
| `/` | DashboardPage | 仪表板，概览统计 |
| `/hosts` | HostsPage | VM 主机管理（SSH 连接/凭据管理） |
| `/nodes` | DevicesPage | 网络设备统一管理 |
| `/testbeds` | TestbedsPage | 测试台管理（设备组 + 环境变量） |
| `/containers` | ContainersPage | Docker 容器管理 |
| `/automation` | AutomationPage | ★ AI 对话 + 代码生成 + 执行 |
| `/fw-api` | FirewallAPIPage | ★ Firewall API 流水线 |
| `/test-cases` | TestCasesPage | 测试用例列表 |
| `/test-runs` | TestRunsPage | 测试运行记录 |
| `/test-results` | TestResultsPage | 测试结果详情 |
| `/topology` | TopologyPage | 拓扑可视化 |
| `/filesync` | FileSyncPage | 文件同步管理 |
| `/gitrepo` | GitRepoPage | Git 仓库管理 |
| `/settings` | SettingsPage | 系统设置（AI 配置等） |
| `/harbor` | SonicStreamPage | Harbor 镜像仓库 |

---

## 8. test_framework 测试框架

### 8.1 设计特点

- **数据驱动**：测试用例（payload + testplan）全部存放在 YAML 文件中，Python 测试文件只定义结构
- **共享资源库**：`src/firewall/resources/` 封装所有资源 CRUD，供 API/CLI/Functional/UI 四层复用
- **自动 teardown**：`TeardownRegistry` 函数级清理注册器，防止用例污染防火墙状态
- **并行安全**：通过 `xdist_group` 按资源类型分组，不同资源类型并行，同类型串行
- **testplan 内嵌**：每条 YAML 用例包含 title/initial/steps/result，执行前打印到日志

### 8.2 框架 fixtures (conftest.py)

```python
@pytest.fixture(scope="session")
def config()     → Config      # 读取 .env
def logger()     → Logger      # 日志
def api_client() → APIClient   # 通用 HTTP 客户端
def cli_client() → CLIClient   # netmiko SSH 客户端
def sonicos_api()→ SonicOSAPI  # SonicOS REST API 封装
def sonicos_cli()→ SonicOSCLI  # SonicOS CLI 封装
def auth_token() → str         # Bearer token
def fw()         → httpx.Client # 简化版 fw session
```

### 8.3 运行测试

```bash
# 单个模块
pytest tests/api/interfaces/ -v -s

# 按 marker
pytest tests/api/ -m smoke          # 冒烟测试
pytest tests/api/ -m "regression and not slow"

# 并行执行
pytest tests/api/ -n 8              # 按 xdist_group 分组

# 生成报告
pytest tests/api/ --alluredir=reports/allure
allure serve reports/allure
```

### 8.4 添加新用例

只需在对应 YAML 文件中追加条目即可，无需修改 Python 代码：

```yaml
# tests/api/data/zones/cases.yaml
create_test_zone:
  id: "create_test_zone"
  title: "创建 Trusted Zone"
  initial: "防火墙正常，TEST_ZONE 不存在"
  steps:
    - "POST /sonicos/zones 创建 Trusted zone"
    - "验证 status.success 为 true"
  result: "Zone 创建成功"
  marks: [smoke]
  method: "POST"
  endpoint: "/api/sonicos/zones"
  payload:
    zones:
      - name: "TEST_ZONE"
        security_type: "trusted"
  expected_status: 200
  expected_fields:
    status.success: true
  teardown:
    method: "DELETE"
    endpoint: "/sonicos/zones/name/TEST_ZONE"
```

---

## 9. MCP Server（可选）

项目包含一个 Model Context Protocol Server (`/sonicautox/mcp_server_setup.md`)，让 Claude Code / AI Agent 可以直接操作 SonicWall 防火墙。

**功能**：
- SonicWall 工具：地址对象/ACL 规则 CRUD、commit/rollback/force_config
- 脚本生成工具：generate_pytest_case、generate_robot_case、save_to_platform
- 平台工具：list_testbeds、list_nodes、list_scripts、upload_script

**安装**：
```bash
cd /sonicautox/mcp
python3 -m venv .venv && source .venv/bin/activate
pip install mcp==1.28.1 fastmcp==3.4.2 httpx==0.27.2 zhipuai jinja2 python-dotenv pydantic
```

---

## 10. 环境变量配置

### Backend 环境变量 (`.env` 或 `docker-compose.yml` environment)

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `SECRET_KEY` | (必填) | JWT 签名密钥 |
| `DATABASE_URL` | `postgresql+asyncpg://...` | 数据库连接 |
| `CORS_ORIGINS` | `http://localhost:5173` | 跨域白名单 |
| `ANTHROPIC_API_KEY` | - | (已弃用，现用 GLM) |
| `GLM_API_KEY` | - | 智谱 AI API Key |
| `GLM_MODEL` | `glm-4-flash` | AI 模型 |
| `AI_PROVIDER` | `zhipuai` | `zhipuai` 或 `deepseek` |
| `AI_BASE_URL` | - | 自定义 AI API URL |
| `WORKER_HOST` | `10.8.106.158` | Worker 主机 IP |
| `WORKER_SSH_USER` | `root` | Worker SSH 用户名 |
| `WORKER_SSH_PASS` | `password` | Worker SSH 密码 |
| `AUTOMATION_BASE_PATH` | `/home/test/sonicauto/automation` | 自动化脚本基础路径 |
| `WORKER_CONTAINER` | `linux-pytest-worker` | Worker Docker 容器名 |
| `TEST_FRAMEWORK_PATH` | `/home/test/sonicauto/test_framework` | 测试框架路径 |
| `RABBITMQ_URL` | `amqp://guest:guest@rabbitmq:5672/` | 消息队列 |
| `REDIS_URL` | `redis://redis:6379/0` | Redis 缓存 |

### test_framework 环境变量 (`.env` on Worker)

| 变量 | 说明 |
|------|------|
| `FIREWALL_HOST` | 防火墙管理 IP |
| `FIREWALL_USERNAME` | 防火墙管理员用户名 |
| `FIREWALL_PASSWORD` | 防火墙密码 |
| `FIREWALL_API_PORT` | API 端口 (默认 443) |
| `FIREWALL_SSH_PORT` | SSH 端口 (默认 22) |
| `LAN_HOST` | LAN 测试主机 IP |
| `LAN_USERNAME` | LAN 主机用户名 |
| `LAN_PASSWORD` | LAN 主机密码 |

---

## 11. 常见问题

### Q: 首次启动后无法登录？
```bash
# 创建超级用户
docker compose exec backend python scripts/create_superuser.py admin Admin@123
```

### Q: AI 对话不生成代码？
- 确认消息包含 `[测试类型: API/CLI/Functional/UI]` 前缀
- 或在 FirewallAPIPage 中先执行 Capture + Generate 产出的 YAML 已可用

### Q: Worker 执行测试报 ImportError？
确保 Worker 容器内已安装所有依赖：
```bash
docker exec linux-pytest-worker pip install pytest requests httpx netmiko paramiko pyyaml python-dotenv allure-pytest urllib3
```

### Q: SSH 连接 Worker 失败？
在主服务器上检查：
```bash
ssh root@<WORKER_HOST> "echo ok"
```
确保密码认证已启用或已配置 SSH key。

### Q: AI 生成 YAML 质量不佳？
- 在 AutomationPage 的 Knowledge 标签页添加自定义 KB 规则
- 使用 `GET /api/v1/fw-api/system-prompt-preview` 检查 system prompt

### Q: 如何切换 AI 提供商？
在 Settings 页面或通过 API 配置：
```json
PUT /api/v1/settings/ai-api
{
  "provider": "deepseek",
  "api_key": "sk-...",
  "model": "deepseek-chat"
}
```

---

> **开发过程**：初始架构搭建 → 355 个 API 端点实现 → Firewall API 流水线 → Automation Chat 对话生成 → Worker 远程执行 → AI 自动调试。详细过程参见项目中各 `CONVERSATION_EXPORT.md` 和 `CLAUDE.md` 文件。
