# SonicAutoX Docker 镜像离线包

> 包含 SonicAutoX 运行所需的全部 7 个 Docker 镜像，可供离线环境下完整部署。

---

## 一、包含的镜像

| 镜像 | 用途 | 标签 |
|------|------|------|
| `postgres` | 关系型数据库 | `15-alpine` |
| `rabbitmq` | 消息队列（含 Web 管理界面） | `3.13-management-alpine` |
| `redis` | 缓存服务 | `7-alpine` |
| `nginx` | 反向代理 | `1.27-alpine` |
| `node` | 前端运行时 | `18-alpine` |
| `python` | 后端运行时 / Worker 容器依赖 | `3.12-slim` |
| `sonicautox-backend` | **自定义镜像**：FastAPI 后端 | `latest` |

---

## 二、导入镜像

将 `sonicautox-images.tar.gz` 拷贝到目标机器后执行：

```bash
# 1. 解压并导入所有镜像
gunzip -c sonicautox-images.tar.gz | docker load

# 2. 验证镜像已加载
docker images | grep -E "postgres|rabbitmq|redis|nginx|node:18|python:3.12|sonicautox-backend"
```

预期输出：
```
sonicautox-backend    latest    ...   676MB
postgres              15-alpine ...   270MB
rabbitmq              3.13-management-alpine ...   160MB
redis                 7-alpine  ...   42MB
nginx                 1.27-alpine ...   52MB
node                  18-alpine ...   130MB
python                3.12-slim ...   150MB
```

---

## 三、配合 sonicautox 源码启动

### 3.1 前提条件

- 目标机器已安装 Docker 和 Docker Compose v2+
- 已将 `sonicautox` 项目源码拷贝到目标机器

### 3.2 启动步骤

```bash
# 1. 进入项目目录
cd /path/to/sonicautox

# 2. 创建 .env（SECRET_KEY 必填）
echo "SECRET_KEY=$(openssl rand -hex 32)" > .env

# 3. 启动所有服务
docker compose up -d

# 4. 检查服务状态
docker compose ps

# 5. 创建管理员账户
docker compose exec backend python scripts/create_superuser.py admin Admin@123
```

### 3.3 访问

| 服务 | URL |
|------|-----|
| 主应用 | `http://<服务器IP>:80` |
| API 文档 | `http://<服务器IP>:80/api/v1/openapi.json` |
| RabbitMQ 管理 | `http://<服务器IP>:15672` (guest/guest) |

---

## 四、镜像详情

### sonicautox-backend（自定义镜像）

基于 `python:3.12-slim` 构建，额外包含：

- **Python 依赖**：FastAPI, SQLAlchemy, asyncpg, alembic, python-jose, bcrypt, httpx, aio-pika, asyncssh, zhipuai 等
- **系统依赖**：gcc, libpq-dev, openssh-client
- **Playwright**：Chromium 浏览器（用于 UI 测试）
- **工作目录**：`/app`
- **启动命令**：`uvicorn app.main:app --host 0.0.0.0 --port 8000`

**如果需要在其他机器上重新构建此镜像**（如代码有更新）：
```bash
cd /path/to/sonicautox
docker compose build backend
```

---

## 五、镜像导出/重新打包

如需在当前机器重新导出镜像：

```bash
docker save -o sonicautox-images.tar \
  postgres:15-alpine \
  rabbitmq:3.13-management-alpine \
  redis:7-alpine \
  nginx:1.27-alpine \
  node:18-alpine \
  python:3.12-slim \
  sonicautox-backend:latest

gzip -f sonicautox-images.tar
# 输出: sonicautox-images.tar.gz (~466MB)
```

---

## 六、各服务端口映射

| 服务 | 容器内端口 | 宿主机端口 | 说明 |
|------|-----------|-----------|------|
| nginx | 80 | 80 | 前端 + API 统一入口 |
| backend | 8000 | - (仅内网) | FastAPI 服务 |
| frontend | 5173 | - (仅内网) | Vite 开发服务器 |
| postgres | 5432 | - (仅内网) | 数据库 |
| rabbitmq | 5672, 15672 | 5672, 15672 | 消息队列 + 管理界面 |
| redis | 6379 | - (仅内网) | 缓存 |

---

## 七、注意事项

1. **数据库**：PostgreSQL 数据存储在 Docker volume `postgres_data` 中，`docker compose down -v` 会删除
2. **镜像版本**：本包使用固定版本标签（如 `15-alpine`），不会自动更新
3. **Worker**：Worker 远程执行需要额外在目标主机上部署 `linux-pytest-worker` 容器（不在本镜像包内），详见项目 README 第 4.3 节
4. **AI 服务**：需要配置智谱 AI API Key（`GLM_API_KEY`）或 DeepSeek API Key，在 Settings 页面或 `.env` 中设置
5. **首次启动**：backend 容器启动时会自动执行 `alembic upgrade head` 建表
