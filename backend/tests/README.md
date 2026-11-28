# Automation Chat 测试体系

为 SonicAutoX 的 **Automation Chat**（对话式 AI 测试套件生成链路）建立的五层测试体系。
核心设计主线：**用确定性约束框住 AI 不确定性** —— 校验器用代码实现、所有循环有硬预算、异常要报错不要吞。

## 五层测试模型

| 层 | 类型 | 用例数 | 是否需真实 LLM | 运行耗时 | 说明 |
|---|---|---|---|---|---|
| **L1** | 单元测试 | 43 | 否（Fake LLM） | <1s | 纯函数 + Fake，验证校验器、分类、降级逻辑 |
| **L2** | 集成测试 | 28 | 否（Fake Agent） | ~10s | ASGI + 真实 PG + Fake LLM/Agent，覆盖生成全链路 |
| **L3** | E2E | 10 | 是（live 标记） | 分钟级 | 需真实 GLM + Worker + 防火墙，CI 不常驻 |
| **L4** | AI 评测 | 8 项指标 | 是（真实 GLM） | 15-20min | 真实模型行为评测，N=3 分布 |
| **L5** | 对抗测试 | 10 | 否 | <1s | Prompt 注入、路径穿越、恶意输入、预算超限 |

> **分层原则**：逻辑正确性用 Fake（快、可控），模型行为用真模型（真实、有成本）。
> L1+L2+L5 在 CI 中必跑（12s 内完成），L4 按需触发，L3 手工触发。

## 目录结构

```
tests/
├── conftest.py                 # 全局 fixture（make_case / make_suite_output 工厂）
├── pytest.ini                  # 配置：testpaths=tests, asyncio_mode=auto, markers
│
├── unit/                       # L1 单元测试
│   ├── test_validate_files.py   # UT-03~06 校验器（YAML/Python/manifest）
│   ├── test_classify.py         # UT-01/02 分类逻辑
│   ├── test_namespace.py        # UT-07/08 多用户路径隔离
│   ├── test_llm_robust.py       # UT-09/13 LLM None 守卫、超时降级、结构化重试
│   ├── test_suite_agent_static.py  # UT-11/12 常量与 Prompt 契约
│   └── test_sse_heartbeat.py    # UT-10 SSE 心跳契约
│
├── integration/                # L2 集成测试
│   ├── conftest.py              # per-test NullPool engine + 全局 session 工厂 patch
│   ├── test_sse_contract.py     # IT-01~03 SSE 事件流契约
│   ├── test_generation_pipeline.py  # IT-04~08 生成全链路（含 G1/G6/G7 回归）
│   ├── test_suite_lifecycle.py  # IT-12/13 套件版本/回滚、多用户隔离
│   ├── test_rag_retrieval.py    # IT-10 RAG 检索命中率
│   └── test_endpoint_guard.py   # G5 端点库比对拦截器（8 用例）
│
├── adversarial/                # L5 对抗测试
│   ├── test_ad02_tool_whitelist.py   # 工具白名单
│   ├── test_ad06_ad07_injection.py   # Prompt 注入 + 路径穿越（G2）
│   ├── test_ad09_research_budget.py  # 研究步数预算（G1）
│   └── test_ad10_malformed_corpus.py # 校验器顶层容器（G4）
│
├── ai_eval/                    # L4 AI 生成质量评测
│   ├── dataset/core.yaml        # 12 样本（4 类型 × 3 复杂度）
│   ├── run.py                   # 真实 GLM 评测运行器（产 reports/*.json）
│   ├── scorers.py               # 8 项确定性打分器
│   ├── test_eval_gate.py        # 门禁断言（读 latest.json → 8 项达标 → 写 latest.md）
│   └── reports/
│       ├── latest.json          # 最新评测原始数据
│       ├── latest.md            # 门禁报告（可读）
│       ├── report.html          # HTML 可视化报告
│       └── known_endpoints.json # 端点库快照（EV-01 比基准）
│
└── fakes/                      # 测试替身
    ├── llm.py                   # FakeLLM（剧本队列，支持异常/None/结构化）
    └── ssh.py                   # FakeSSH（内存 FS，as_module() 塞 sys.modules）
```

## 快速开始

### 前置条件

- Docker 环境运行 backend 容器（或本地 `pip install -r requirements.txt`）
- PostgreSQL 可连接（集成测试用）
- 环境变量：`GLM_API_KEY`（L4 评测需要）

### 运行命令

```bash
# 全量（L1+L2+L5，102 条，约 12s）
python -m pytest tests -q

# 仅单元测试
python -m pytest tests/unit -q

# 仅集成测试
python -m pytest tests/integration -q

# 仅对抗测试（CI 必跑）
python -m pytest tests/adversarial -q

# L3 E2E（需真实环境）
python -m pytest tests -m live -q

# L4 AI 评测（真实 GLM，约 15-20min）
cd tests/ai_eval && python run.py
# 评测完成后跑门禁（秒级）
python -m pytest tests/ai_eval/test_eval_gate.py -q
```

## L4 评测流水线

### 8 项准出门禁

| 指标 | 门槛 | 实测（N=3, 36 样本） |
|---|---|---|
| EV-01 端点真实率 | ≥95% | 100%（32/32） |
| EV-02 格式合规率 | ≥98% | 100% |
| EV-03 一次生成成功率 | ≥90% | 94.4%（34/36） |
| EV-04 分类准确率 | ≥95% | 100% |
| EV-05 必调工具命中率 | 100% | 100% |
| EV-06 自修复收敛率 | ≥70% | 100%（2/2） |
| EV-07 P95 延迟 | ≤120s | 97.0s |
| EV-08 Token 均值 | ≤60k | 12,431/样本 |

### 执行与门禁分离

- **`run.py`**：跑真实 GLM，逐 chunk 手动迭代异步生成器（`wait_for` 不能包 async generator），整轮单次 patch usage callback，产 `reports/latest.json`
- **`test_eval_gate.py`**：读 `latest.json` + `known_endpoints.json` → `score_all()` → 断言无 failed → 写 `latest.md`

> 分离的好处：评测慢（分钟级）但门禁快（秒级），CI 可以分开调度。

## 关键设计决策

### 1. Fake LLM vs 真实 GLM

L1/L2 用 `FakeLLM`（剧本队列）：测代码逻辑，毫秒级响应，可控可复现。
L4 用真实 GLM：测模型在约束下的真实表现。

### 2. 集成测试的 event loop 问题

pytest-asyncio 0.24 每用例独立 event loop，但全局 SQLAlchemy async engine 的连接池绑定首个使用者 loop → 跨用例复用报 "Event loop is closed"。

**修复**：每用例独立 `NullPool` engine + autouse fixture patch `app.core.mcp_tools.AsyncSessionLocal`（from-import 已绑定到使用方命名空间，须 patch 使用方而非定义方）。

### 3. 确定性约束（防 AI 不确定性）

| 约束 | 常量 | 作用 |
|---|---|---|
| 研究步数上限 | `MAX_RESEARCH_STEPS=6` | 防 Agent 无限循环 |
| RAG 单工具预算 | `RAG_MAX_CALLS=2` | 防反复检索 |
| per-chunk 超时 | `RESEARCH_CHUNK_TIMEOUT_S=60` | 降级继续，不整体失败 |
| repair 轮数 | 1 轮 | 防 Token 爆炸与震荡 |
| 结构化重试 | 1 次（仅 missing 字段） | 仅对可补全错误重试 |

### 4. 端点幻觉治理（G5 + G7）

- **G5 拦截**：生成后 `check_endpoints_against_library()` 逐段比对端点库，errors 触发 repair
- **G7 修复**：repair 时注入该模块真实端点清单，让模型做选择题而非再猜一次
- 端点真实率从 58.3% 提升到 100%

## 缺陷修复记录

| 编号 | 缺陷 | 修法 |
|---|---|---|
| G1 | 研究循环无硬截断 | `MAX_RESEARCH_STEPS=6` + warning break |
| G2 | sync 路径穿越 | 路径合法性校验，拒绝 `../` 与绝对路径 |
| G4 | `validate_files` 顶层非 list 崩溃 | 顶层容器类型守卫 |
| G5 | LLM 端点幻觉无拦截 | 端点库比对拦截器 + 模块包含式匹配 |
| G6 | RAG 单工具无预算 | `RAG_MAX_CALLS=2` 硬截断 |
| G7 | repair 无正确答案 | 注入真实端点清单 |
| G8 | 结构化输出缺字段崩溃 | ValidationError 缺字段有界重试 |

## 报告与文档

- 评测报告（可读）：`tests/ai_eval/reports/latest.md`
- 评测报告（HTML）：`tests/ai_eval/reports/report.html`
- 测试执行计划：`../../简历/auto_chat_exec_plan.md`
- 面试问答：`../../简历/AIchattestqa.md`
