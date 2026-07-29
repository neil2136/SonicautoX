# SonicAutoX 新环境迁移部署指南

> 目标：在 A 主机搭建测试平台，B 主机部署 Worker 执行 pytest，全程离线使用预构建镜像。

---

## 目录

- [零、准备工作](#零准备工作)
- [一、A 主机 — 测试平台搭建](#一a-主机--测试平台搭建)
- [二、B 主机 — Worker 远程执行环境搭建](#二b-主机--worker-远程执行环境搭建)
- [三、配置 SSH 互信（A → B）](#三配置-ssh-互信a--b)
- [四、联动验证](#四联动验证)
- [五、后续操作](#五后续操作)
- [六、故障排查](#六故障排查)

---

## 零、准备工作

### 0.1 需要拷贝到两台机器的文件

从源环境拷贝以下目录到 A 主机（测试平台主机）：

```
源环境                              目标（A 主机）
/sonicautox/dockers/          →    /data/sonicautox/dockers/
/sonicautox/                  →    /data/sonicautox/
```

> **注意**：源环境的 `sonicautox/.env` 和 `sonicautox/source_code/test_framework/.env` 可能包含真实的凭据，请先清除敏感内容或使用 `.env.example` 替换。

### 0.2 网络规划

| 主机 | 角色 | 需要开放的端口 | 假设 IP |
|------|------|-------------|---------|
| A 主机 | 测试平台 | 80 (nginx), 15672 (RabbitMQ Web) | `192.168.1.10` |
| B 主机 | Worker 执行 | 22 (SSH) | `192.168.1.20` |

> 以下所有示例使用上述 IP，请替换为实际 IP。

---

## 一、A 主机 — 测试平台搭建

### 1.1 安装 Docker 环境

```bash
# === A 主机 ===

# 安装 Docker
curl -fsSL https://get.docker.com | bash

# 启动 Docker
systemctl enable docker && systemctl start docker

# 验证
docker --version
docker compose version
```

> 如果目标机器无法联网，需提前下载 docker 离线包并手动安装。参考：[Docker 离线安装文档](https://docs.docker.com/engine/install/)

### 1.2 拷贝源文件

```bash
# === A 主机 ===

# 假设通过 U 盘 / scp / nfs 已将文件放到 /data 目录
ls /data/
# 应有: aitestplatform/  sonicautox/
```

### 1.3 导入 Docker 镜像

```bash
# === A 主机 ===

cd /data/sonicautox/dockers

# 导入所有镜像
gunzip -c sonicautox-images.tar.gz | docker load

# 验证（应看到 7 个镜像）
docker images | grep -E "postgres|rabbitmq|redis|nginx|node|python|sonicautox-backend"
```

预期输出：
```
sonicautox-backend    latest    ...   676MB
postgres              15-alpine ...
rabbitmq              3.13-management-alpine ...
redis                 7-alpine  ...
nginx                 1.27-alpine ...
node                  18-alpine ...
python                3.12-slim ...
```

### 1.4 配置环境变量

> **安全提醒**：以下所有密码和密钥**必须**修改为强随机值，切勿使用示例中的弱密码。

```bash
# === A 主机 ===

cd /data/sonicautox

# 复制模板文件
cp .env.example .env

# 编辑 .env，务必修改以下所有标记为 change-me 的值
vi .env
```

**.env 必需配置项说明**：

| 变量 | 说明 | 生成命令 |
|------|------|---------|
| `SECRET_KEY` | JWT 签名密钥（≥32字符） | `python -c "import secrets; print(secrets.token_hex(32))"` |
| `POSTGRES_PASSWORD` | 数据库密码 | 自行设置强密码 |
| `RABBITMQ_PASS` | RabbitMQ 密码 | 自行设置强密码 |
| `GLM_API_KEY` | 智谱AI API Key | 在 https://open.bigmodel.cn/ 获取 |
| `WORKER_HOST` | B 主机 IP | 填实际 IP |
| `WORKER_SSH_PASS` | B 主机 SSH 密码 | 填实际密码 |

完整 `.env` 示例：

```bash
# JWT 签名密钥（务必修改）
SECRET_KEY=CHANGE_ME_$(python -c "import secrets; print(secrets.token_hex(32))")

# 数据库
POSTGRES_USER=sonicautox
POSTGRES_PASSWORD=CHANGE_ME_DB_PASSWORD
POSTGRES_DB=sonicautox
DATABASE_URL=postgresql+asyncpg://sonicautox:CHANGE_ME_DB_PASSWORD@db:5432/sonicautox
DATABASE_SYNC_URL=postgresql://sonicautox:CHANGE_ME_DB_PASSWORD@db:5432/sonicautox

# CORS（填 A 主机实际 IP）
CORS_ORIGINS=http://192.168.1.10,http://localhost:5173

# RabbitMQ
RABBITMQ_USER=sonicautox
RABBITMQ_PASS=CHANGE_ME_RABBIT_PASSWORD
RABBITMQ_URL=amqp://sonicautox:CHANGE_ME_RABBIT_PASSWORD@rabbitmq:5672/

# Redis
REDIS_URL=redis://redis:6379/0

# AI Provider
AI_PROVIDER=zhipuai
GLM_API_KEY=YOUR_GLM_API_KEY_HERE
GLM_MODEL=glm-4-flash
ANTHROPIC_API_KEY=

# Worker SSH（填 B 主机实际 IP 和凭据）
WORKER_HOST=192.168.1.20
WORKER_SSH_USER=root
WORKER_SSH_PASS=YOUR_B_HOST_PASSWORD
AUTOMATION_BASE_PATH=/home/test/sonicauto/automation
WORKER_CONTAINER=linux-pytest-worker
```

> `docker-compose.yml` 中所有敏感值均已改为 `${VAR}` 环境变量引用，只需配置 `.env` 即可生效，无需修改 compose 文件。

### 1.5 启动所有服务

```bash
# === A 主机 ===
cd /data/sonicautox

# 启动（镜像已导入，无需拉取）
docker compose up -d

# 等待所有服务就绪（约 30 秒）
docker compose ps
# 应看到 6 个服务均为 Up 状态：db, rabbitmq, redis, backend, frontend, nginx

# 查看启动日志
docker compose logs backend | tail -20
# 应看到 "Uvicorn running on http://0.0.0.0:8000"
```

### 1.6 创建管理员账户

```bash
# === A 主机 ===
docker compose exec backend python scripts/create_superuser.py admin Admin@123
```

### 1.7 验证平台可用

浏览器访问：
- 主应用：`http://192.168.1.10`
- API 文档：`http://192.168.1.10/api/v1/openapi.json`
- RabbitMQ 管理：`http://192.168.1.10:15672`（用户名/密码为 `.env` 中 `RABBITMQ_USER` / `RABBITMQ_PASS`）

用 `admin / Admin@123` 登录，确认能进入 Dashboard。

---

## 二、B 主机 — Worker 远程执行环境搭建

### 2.1 安装 Docker

```bash
# === B 主机 ===

curl -fsSL https://get.docker.com | bash
systemctl enable docker && systemctl start docker
docker --version
```

### 2.2 导入 Python 镜像

从 A 主机拷贝镜像包，或单独导出 `python:3.12-slim`：

```bash
# 方案 A：从 A 主机 scp 完整镜像包
scp root@192.168.1.10:/data/sonicautox/dockers/sonicautox-images.tar.gz /tmp/
gunzip -c /tmp/sonicautox-images.tar.gz | docker load

# 方案 B：只导出 python 镜像并拷贝
# （在 A 主机执行）
docker save python:3.12-slim | gzip > /tmp/python-3.12-slim.tar.gz
scp /tmp/python-3.12-slim.tar.gz root@192.168.1.20:/tmp/
# （在 B 主机执行）
gunzip -c /tmp/python-3.12-slim.tar.gz | docker load
```

### 2.3 创建目录结构

```bash
# === B 主机 ===

mkdir -p /home/test/sonicauto/{test_framework,automation/_libs}
```

### 2.4 部署 test_framework

从 A 主机拷贝 test_framework 到 B 主机：

```bash
# === A 主机上执行 ===
scp -r /data/sonicautox/source_code/test_framework root@192.168.1.20:/home/test/sonicauto/
```

### 2.5 配置 Worker 端环境变量

```bash
# === B 主机 ===

cat > /home/test/sonicauto/test_framework/.env << 'EOF'
# 防火墙连接信息（根据实际环境填写）
FIREWALL_HOST=YOUR_FIREWALL_IP
FIREWALL_USERNAME=admin
FIREWALL_PASSWORD=YOUR_FIREWALL_PASSWORD
FIREWALL_API_PORT=443
FIREWALL_SSH_PORT=22

# 测试环境
ENV=test
LOG_LEVEL=INFO
EOF
```

### 2.6 创建 Worker Docker 容器

```bash
# === B 主机 ===

# 创建长期运行的 Python 容器
docker run -d --name linux-pytest-worker \
  --network host \
  -v /home/test/sonicauto:/home/test/sonicauto \
  -w /home/test/sonicauto/test_framework \
  python:3.12-slim \
  sleep infinity

# 在容器内安装测试依赖
docker exec linux-pytest-worker pip install --no-cache-dir \
  pytest requests httpx netmiko paramiko \
  pyyaml python-dotenv allure-pytest urllib3

# 验证
docker exec linux-pytest-worker python3 --version
# 输出: Python 3.12.x

docker exec linux-pytest-worker python3 -c "import pytest; print(pytest.__version__)"
# 输出: 8.0.0（或更高）
```

### 2.7 验证 Worker 可用性

在 B 主机本地测试能否访问防火墙：

```bash
# === B 主机 ===

docker exec linux-pytest-worker bash -c "
cd /home/test/sonicauto/test_framework &&
python3 -c \"
import os, sys
sys.path.insert(0, 'src')
from dotenv import load_dotenv
load_dotenv()
from src.firewall.sonicos_api import SonicOSAPI

api = SonicOSAPI(
    os.environ['FIREWALL_HOST'],
    os.environ['FIREWALL_USERNAME'],
    os.environ['FIREWALL_PASSWORD'],
    int(os.environ.get('FIREWALL_API_PORT', 443))
)
api.login()
print('✅ 防火墙连接成功')
\"
"
```

---

## 三、配置 SSH 互信（A → B）

A 主机的 backend 容器需要通过 SSH 连接到 B 主机，推送测试文件并执行命令。

### 3.1 在 A 主机配置 SSH 密码认证

```bash
# === A 主机 ===

# 测试密码 SSH 是否可达
ssh -o StrictHostKeyChecking=no root@192.168.1.20 "echo SSH_OK"
# 输入 B 主机 root 密码，应输出: SSH_OK
```

### 3.2（可选）配置 SSH Key 免密登录

```bash
# === A 主机 ===

# 生成 SSH Key（如果还没有）
ssh-keygen -t rsa -b 4096 -f ~/.ssh/id_rsa -N ""

# 复制公钥到 B 主机
ssh-copy-id root@192.168.1.20

# 验证免密登录
ssh root@192.168.1.20 "docker exec linux-pytest-worker python3 --version"
# 应直接输出 Python 版本，无需密码
```

### 3.3 重启 A 主机 backend 使配置生效

```bash
# === A 主机 ===
cd /data/sonicautox
docker compose restart backend
```

---

## 四、联动验证

### 4.1 在 A 主机平台上添加 B 主机为 VM Host

1. 浏览器登录 `http://192.168.1.10`
2. 进入 **Hosts（主机管理）** 页面
3. 添加新主机：
   - Name: `worker-host`
   - IP: `192.168.1.20`
   - SSH 用户名: `root`
   - SSH 密码: B 主机密码

### 4.2 验证 Save Suite 功能

1. 进入 **Automation** 页面
2. 新建一个对话，输入：
   ```
   [测试类型: API]
   功能模块: 接口配置
   获取防火墙所有接口列表
   ```
3. AI 生成代码后，点击 **Save** 按钮
4. 检查 B 主机是否收到文件：
   ```bash
   # === B 主机 ===
   ls /home/test/sonicauto/test_framework/tests/api/
   ```
5. 点击 **Run on SSH** 执行测试

### 4.3 验证 Firewall API 流水线

1. 先在 **Nodes（节点）** 页面添加防火墙节点（firewall 类型，填防火墙 IP 和凭据）
2. 进入 **FW API** 页面
3. 选择防火墙节点和模块（如 `interfaces`），点击 **Capture**
4. 捕获完成后点击 **Generate**，AI 生成 YAML 用例
5. 点击 **Sync** 推送到 Worker

---

## 五、后续操作

### 5.1 日常管理命令

```bash
# === A 主机 ===
cd /data/sonicautox

# 查看所有服务状态
docker compose ps

# 查看后端日志
docker compose logs -f backend

# 停止平台
docker compose down

# 启动平台
docker compose up -d

# 完全重置（⚠️ 会删除所有数据）
docker compose down -v && docker compose up -d
```

### 5.2 Worker 维护

```bash
# === B 主机 ===

# 重启 Worker 容器
docker restart linux-pytest-worker

# 进入 Worker 容器
docker exec -it linux-pytest-worker bash

# 更新 test_framework（从 A 主机同步最新的测试用例）
# 在 A 主机执行：
rsync -avz /data/sonicautox/source_code/test_framework/tests/ \
  root@192.168.1.20:/home/test/sonicauto/test_framework/tests/
```

### 5.3 配置 AI 服务

登录平台后进入 **Settings** 页面，或在 `.env` 中配置：

```bash
# 智谱 AI（国内可用）
GLM_API_KEY=your_zhipu_api_key
GLM_MODEL=glm-4-flash
AI_PROVIDER=zhipuai

# 或者 DeepSeek
AI_PROVIDER=deepseek
GLM_API_KEY=sk-your-deepseek-key
GLM_MODEL=deepseek-chat
AI_BASE_URL=https://api.deepseek.com
```

### 5.4 添加防火墙节点

在平台上使用前需要先注册防火墙：
1. 进入 **Nodes（设备管理）** 页面
2. 添加节点，类型选 `firewall`，填入防火墙 IP 和管理凭据
3. 确认状态为 Active

### 5.5 安全配置注意事项（重要）

以下配置项在代码仓库中已清空硬编码值，部署时**必须**重新定义：

| 配置项 | 涉及文件 | 说明 |
|--------|---------|------|
| `SECRET_KEY` | `.env` → `config.py` | JWT 签名密钥，启动时强制检查 |
| `POSTGRES_PASSWORD` | `.env` → `docker-compose.yml` | 数据库密码 |
| `RABBITMQ_PASS` | `.env` → `docker-compose.yml` | RabbitMQ 密码 |
| `GLM_API_KEY` | `.env` → `ai_client.py` | 智谱AI API Key（**必须设置**，否则 AI 功能不可用） |
| `WORKER_HOST` | `.env` → `automation.py` | Worker 主机 IP |
| `WORKER_SSH_PASS` | `.env` → `automation.py` | Worker SSH 密码 |
| `DATABASE_URL` | `.env` → `config.py` | 数据库连接串（含密码） |
| `RABBITMQ_URL` | `.env` → `config.py` | RabbitMQ 连接串（含密码） |

> **规则**：所有含密码、密钥、内网 IP 的配置均通过 `.env` 注入，`.env` 已在 `.gitignore` 中排除。模板文件 `.env.example` 不含真实凭据，可安全提交到版本控制。

---

## 六、故障排查

### 6.1 A 主机服务未正常启动

```bash
# 检查某个服务的日志
docker compose logs db
docker compose logs backend
docker compose logs nginx

# 检查端口占用
ss -tlnp | grep -E "80|5432|5672|6379|8000|5173"
```

### 6.2 Backend 启动失败：数据库连接问题

```bash
# 确认 db 容器已就绪
docker compose exec db pg_isready -U sonicautox

# 手动运行 alembic
docker compose exec backend alembic upgrade head
```

### 6.3 Worker 执行测试报 ImportError

```bash
# === B 主机 ===

# 安装缺失的依赖
docker exec linux-pytest-worker pip install <缺失的包名>

# 常见缺失：httpx, urllib3, netmiko
docker exec linux-pytest-worker pip list | grep -E "httpx|urllib3|netmiko"
```

### 6.4 SSH 连接 Worker 超时

```bash
# === A 主机 ===

# 确认 B 主机 SSH 可达
ssh -v root@192.168.1.20 "echo ok"

# 检查 B 主机防火墙
# === B 主机 ===
ufw status
# 确保 22 端口已开放
```

### 6.5 前端页面空白 / 404

```bash
# === A 主机 ===

# 检查 nginx 是否正确代理
docker compose logs nginx

# 确认 frontend 容器正常运行
docker compose logs frontend

# 重启前端（若 node_modules 安装不完整）
docker compose restart frontend
```

### 6.6 镜像导入失败

```bash
# 确认 tar.gz 文件完整性
gunzip -t sonicautox-images.tar.gz
# 无输出 = 文件完整

# 手动解压后导入
gunzip -k sonicautox-images.tar.gz
docker load < sonicautox-images.tar
```

---

> **迁移检查清单**：
> - [ ] A 主机 Docker 已安装
> - [ ] A 主机镜像已导入（7 个镜像）
> - [ ] A 主机 `.env` 已创建并填写所有必需变量（参考 5.5 安全配置表）
> - [ ] A 主机 `docker compose up -d` 成功
> - [ ] A 主机平台可访问（http://IP:80）
> - [ ] A 主机管理员已创建
> - [ ] B 主机 Docker 已安装
> - [ ] B 主机 `python:3.12-slim` 镜像已导入
> - [ ] B 主机 `test_framework` 已拷贝
> - [ ] B 主机 `.env` 已配置防火墙凭据
> - [ ] B 主机 `linux-pytest-worker` 容器已运行
> - [ ] A → B SSH 连通
> - [ ] A 主机 Hosts 页面已添加 B 主机
> - [ ] 联动测试通过（Save Suite → Run on SSH）
