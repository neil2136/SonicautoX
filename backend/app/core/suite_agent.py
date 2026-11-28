"""Suite-generation agent orchestrator (Phase 2).

Pipeline (event-driven, wrapped by the /messages/v2 SSE endpoint):

  1. CLASSIFY  - structured call deciding test_type / module / readiness
  2. RESEARCH  - a LangGraph tool-calling agent gathers REAL context:
                   captured endpoints + test_framework RAG snippets + rules
  3. GENERATE  - structured-output call producing typed files (no regex)
  4. VALIDATE  - deterministic static check; one bounded self-repair pass
  5. DONE      - typed AgentSuiteOutput payload persisted as draft by caller

The agent never writes to the DB itself; the endpoint persists the validated
typed result into GeneratedSuite.
"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import AsyncIterator, Optional

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from app.core.framework_source import get_default_source
from app.core.llm import ainvoke_structured, get_llm
from app.core.mcp_tools import (build_tools, check_endpoints_against_library,
                                list_module_endpoints, validate_files)
from app.core.suite_schemas import AgentSuiteOutput, ResearchBrief

logger = logging.getLogger("suite_agent")

MAX_RESEARCH_STEPS = 6
RAG_MAX_CALLS = 2  # search_framework_knowledge 单工具预算（G6，与 RESEARCH_PROMPT 对齐）
# Per-chunk timeout for the LangGraph research agent's astream loop.
# Each yield should normally arrive <10s; if no chunk arrives within 60s
# we treat research as stuck and fall back to whatever was collected so far
# (downstream generate still works with empty research_text).
RESEARCH_CHUNK_TIMEOUT_S = 60
# GENERATE emits 3 full files (YAML cases + Python wrapper + manifest);
# measured ~160s on glm-5.3-flash for a normal suite. Allow 300s so a
# function_calling->fallback retry sequence cannot exhaust the budget.
GENERATE_TIMEOUT_S = 300
# GLM-5.x forces thinking on (cannot disable) but reasoning depth is
# selectable. Default "max" burns huge hidden reasoning tokens on templated
# tasks: measured generate 162s @ max vs 21-34s @ low for the same suite.
# All four stages work well at low because tool choice is fixed by the
# research prompt and generation/repair are bound to concrete schemas +
# real data; only bump a stage to "high" if quality regresses.
EFFORT_CLASSIFY = "low"
EFFORT_RESEARCH = "low"
EFFORT_GENERATE = "low"
EFFORT_REPAIR = "low"

RESEARCH_PROMPT = """\
你是 SonicWall 防火墙 test_framework 测试生成的【研究助手】，你不写测试文件，只收集准确上下文。
针对用户需求，调用工具收集:
1. search_endpoints - 真实 REST 端点(method/path/请求体/状态码)。
2. search_framework_knowledge - 真实资源类、CRUDBaseTest helper、conftest fixture、
   wrapper 模板和 YAML 样例。一次查询覆盖 helper 写法，一次查询覆盖样例用例即可。
3. load_generation_rules - 必须遵守的用户自定义规则。
4. get_framework_status - 目标框架版本。

严格调用纪律(总共不超过 %d 次，追求快):
- search_endpoints / load_generation_rules / get_framework_status 各只调用 1 次；
- search_framework_knowledge 最多调用 2 次，且两次 query 必须明显不同(一次查
  helper/fixture，一次查 YAML 样例)，禁止用相同或相近参数重复检索；
- 拿到上述信息立即输出研究简报，不要反复确认或补充检索。
用中文给出简短研究简报:
- 目标模块与测试类型 / 涉及的真实端点(method+path)
- 必须使用的基类/fixture/helper 及导入路径 / 关键规则 / 可参考样例文件
禁止臆造端点或 helper 名称，只能陈述工具返回的内容。
""" % MAX_RESEARCH_STEPS

CLASSIFY_PROMPT = """\
判断用户的测试需求是否足以生成测试套件，并解析测试类型与目标模块。
- test_type: 出现 /sonicos/ 路径或明确说"接口/API" => api；命令行/CLI => cli；
  界面/UI/页面 => ui；端到端/业务流程/连通性 => functional。
- module: SonicOS 模块名(interfaces/zones/address_objects/access_rules/cli/...)。
- 若信息不足以生成(既无测试类型线索也无明确模块/目标)，ready_to_generate=false，
  并给出唯一一个最关键的澄清问题(中文)。
- 只要能合理推断测试类型和模块就 ready_to_generate=true，不要过度追问。
"""

GENERATE_PROMPT = """\
你是 SonicOS 防火墙测试套件生成器，基于 test_framework 固定底座。
严格依据【用户需求】和【研究数据】生成文件。研究数据里的端点、基类、fixture、
helper 和规则必须照用，禁止臆造不存在的接口或导入。

端点铁律（违反将被校验器拦截）:
- YAML 中每个 case 的 method/endpoint 必须逐字复制自【研究数据】search_endpoints
  返回的真实条目，包括 URL 中的连字符/斜杠/版本段（如 dhcp-server 不是 dhcp/server，
  ipv4 段不可省略）。
- 禁止把业务术语（如 "DHCP scope"）转写为 URL 路径；研究数据中没有的端点
  一律不得出现。路径参数用真实值（如 name/X3）。

输出结构铁律（违反将被 Pydantic 拦截，只有一次自动补全机会）:
- 顶层必须同时包含以下 5 个字段: summary / test_type / module / files / manifest。
- summary: 一行中文概括本套件；test_type: api/cli/ui/functional 之一；
  module: 目标模块（如 dhcp / interfaces / cli）。
- files: 所有文件的数组；每个元素含 name/language/content 三字段。
- manifest 是嵌套对象，含 module / framework / test_file / yaml_file 四个字段；
  禁止把 manifest 的字段平铺到顶层（否则 summary/test_type/files 4 个字段缺失
  会触发 ValidationError）。

通用约定:
- FRAMEWORK ROOT: /home/test/sonicauto/test_framework/
- 认证: POST /sonicos/auth {"override":false,"snwl":true} 后用 Bearer token。
- 任何 PUT/POST/DELETE 修改配置后必须调用 post_pending_config() 提交，GET 校验放在提交之后。
- 文件必须完整可运行，禁止 # omitted / # placeholder / <...>。
- 每个资源名加唯一前缀(如 ai_<module>_)，避免多用户并行执行时互相污染。

test_type=api 生成三个文件:
1) YAML 用例 tests/api/data/<module>/<feature>_cases.yaml。
   【顶层结构·必须严格照抄】顶层就是「case_id -> 用例对象」的平铺映射，
   禁止再包 module/feature/cases 等外层键，禁止使用数组。正确骨架:
   ai_<feature>_get:
     id: ai_<feature>_get
     title: "..."
     initial: "..."
     steps: ["..."]
     result: "..."
     marks: [smoke]
     method: GET
     endpoint: /sonicos/...
     expected_status: 200
     expected_fields:
       status.success: true
   ai_<feature>_put:
     id: ai_<feature>_put
     ...（写操作正向用例带 payload；具名资源 PUT/PATCH 或 DELETE 带 setup；teardown 清理）
   每个 case 字段: id/title/initial/steps/result/marks/method/endpoint/expected_status，
   写操作正向用例需 payload。至少 3 个用例: GET 正向、POST/PUT 正向、
   负向(不存在资源返回 400 E_NO_MATCH)。
   YAML 语法必须可被 yaml.safe_load 解析，严格遵守:
   - title/initial/result 等任何标量值，只要包含冒号":"、花括号{{}}、
     方括号[]、井号"#"，或是 JSON 片段，一律用双引号包起来，例如
     result: "返回 200，info[0].code 为 E_OK"；
   - 描述字段用简洁中文，不要在 result/title 里内联未加引号的 JSON；
   - payload/setup/teardown 用真正的 YAML 嵌套结构，不要写成字符串。
2) Python wrapper tests/api/<module>/test_<feature>.py，固定模板(不要写业务逻辑):
   import pytest
   from tests.api.bin.api_helpers import CRUDBaseTest, load_cases
   class TestX(CRUDBaseTest):
       @pytest.mark.parametrize("case", load_cases("<module>", "<feature>_cases.yaml"))
       def test_case(self, case, fw, teardown_registry):
           self.execute_case(getattr(fw, "<module>"), case, teardown_registry)
3) 第三个文件名必须精确为 manifest.json（禁止加任何前后缀，如 manifest_x3.json），
   内容: {"module","framework":true,"test_file","yaml_file"}

test_type=cli/ui/functional 生成两个文件: 单个 Python 测试文件 + manifest.json。
- cli: 继承 tests.cli.bin.cli_helpers.BaseCLITest，@pytest.mark.cli
- ui: 继承 tests.ui.bin.ui_helpers.BaseUITest + FWPage，@pytest.mark.ui，playwright headless
- functional: 继承 tests.functional.bin.functional_helpers.BaseFunctionalTest，@pytest.mark.functional
summary 用一句中文概括本套件。
"""


def _event(event: str, **kw) -> dict:
    return {"event": event, **kw}


async def _full_validation(files: list, test_type: str | None, module: str | None) -> dict:
    """静态校验 + api 类型的端点库比对（G5 生成期拦截，errors 触发 repair）。"""
    result = validate_files(files)
    if test_type == "api" and module:
        ep_errors = await check_endpoints_against_library(files, module)
        if ep_errors:
            result["errors"] = result["errors"] + ep_errors
            result["valid"] = False
    return result


async def run_generation_events(
    db,
    requirement: str,
    history: Optional[list[dict]] = None,
    test_type_hint: Optional[str] = None,
) -> AsyncIterator[dict]:
    """Yield phase events. Terminal event is 'clarify' or 'done'."""
    history = history or []
    # Per-stage reasoning depth. classify/generate are templated/structured
    # (low is enough and ~8x faster); research decides tool calls and repair
    # fixes real validation/pytest failures, so they keep high.
    llm_classify = get_llm(reasoning_effort=EFFORT_CLASSIFY)
    llm_research = get_llm(reasoning_effort=EFFORT_RESEARCH)
    llm_generate = get_llm(reasoning_effort=EFFORT_GENERATE)
    llm_repair = get_llm(reasoning_effort=EFFORT_REPAIR)

    # ── 1. CLASSIFY ──────────────────────────────────────────────────────
    yield _event("phase", phase="classify")
    recent = history[-6:]
    hint = f"\n(前端已指定测试类型: {test_type_hint})" if test_type_hint else ""
    try:
        brief: ResearchBrief = await ainvoke_structured(llm_classify, ResearchBrief, [
            SystemMessage(content=CLASSIFY_PROMPT),
            *[HumanMessage(content=h["content"]) if h["role"] == "user"
              else AIMessage(content=h.get("content") or "") for h in recent],
            HumanMessage(content=requirement + hint),
        ])
    except Exception as e:
        logger.exception("classify stage failed")
        msg = f"{type(e).__name__}: {e}" if str(e) else type(e).__name__
        yield _event("error", stage="classify", message=msg[:500])
        return
    yield _event("classified", test_type=brief.test_type, module=brief.module,
                 ready=brief.ready_to_generate)

    if not brief.ready_to_generate:
        yield _event("clarify", question=brief.clarifying_question
                     or "请说明要测试的类型(API/CLI/UI/Functional)和目标模块。")
        return

    # ── 2. RESEARCH (tool-calling LangGraph agent) ───────────────────────
    yield _event("phase", phase="research")
    tools = build_tools()
    research_agent = create_agent(llm_research, tools, system_prompt=RESEARCH_PROMPT)
    tool_trace: list[dict] = []
    tool_results: list[str] = []
    final_brief = ""
    research_timeout = False
    rag_calls = 0
    rag_overflow = False
    try:
        # Iterate the agent manually so we can apply a per-chunk timeout.
        # If a chunk takes longer than RESEARCH_CHUNK_TIMEOUT_S the loop is
        # aborted and we fall back to whatever was collected so far.
        aiter = research_agent.astream(
            {"messages": [HumanMessage(content=(
                f"测试类型: {brief.test_type}\n目标模块: {brief.module}\n需求: {requirement}"))]},
            stream_mode="updates",
        )
        while True:
            try:
                chunk = await asyncio.wait_for(aiter.__anext__(), timeout=RESEARCH_CHUNK_TIMEOUT_S)
            except StopAsyncIteration:
                break
            except asyncio.TimeoutError:
                research_timeout = True
                break
            for node_data in chunk.values():
                messages = node_data.get("messages", []) if isinstance(node_data, dict) else []
                for msg in messages:
                    if isinstance(msg, AIMessage) and getattr(msg, "tool_calls", None):
                        for tc in msg.tool_calls:
                            # G6: 单工具预算（RAG ≤2）代码级强制 —— 超限调用
                            # 不计入 trace，直接截断研究阶段（与 G1 同哲学）。
                            if tc["name"] == "search_framework_knowledge":
                                if rag_calls >= RAG_MAX_CALLS:
                                    rag_overflow = True
                                    break
                                rag_calls += 1
                            tool_trace.append({"tool": tc["name"], "args": tc.get("args", {})})
                            yield _event("tool_call", name=tc["name"], args=tc.get("args", {}))
                    elif isinstance(msg, ToolMessage):
                        tool_results.append(f"[{getattr(msg, 'name', 'tool')}]\n{msg.content}")
                    elif isinstance(msg, AIMessage) and not getattr(msg, "tool_calls", None):
                        final_brief = msg.content or final_brief
            # G1: 步数预算的代码级硬截断 —— Prompt 纪律之外的确定性兜底，
            # 模型不遵守 MAX_RESEARCH_STEPS 时强制收敛（AD-09/IT-05）。
            if len(tool_trace) >= MAX_RESEARCH_STEPS:
                yield _event("warning", stage="research",
                             message=f"研究工具调用达到预算 {MAX_RESEARCH_STEPS} 次，已截断并继续 generate")
                break
            if rag_overflow:
                yield _event("warning", stage="research",
                             message=f"search_framework_knowledge 超过 {RAG_MAX_CALLS} 次预算，已截断并继续 generate")
                break
        research_text = "## 工具检索到的真实数据\n" + "\n\n".join(tool_results)
        if final_brief:
            research_text += "\n\n## 研究简报\n" + final_brief
        if research_timeout:
            yield _event("warning", stage="research",
                         message=f"research 单步超过 {RESEARCH_CHUNK_TIMEOUT_S}s，已用部分数据继续 generate")
    except Exception as e:
        logger.exception("research agent failed")
        msg = f"{type(e).__name__}: {e}" if str(e) else type(e).__name__
        yield _event("warning", stage="research", message=msg[:300])
        research_text = "\n\n".join(tool_results)

    try:
        fw_commit = get_default_source().checkout().commit
    except Exception:
        fw_commit = None

    # ── 3. GENERATE (structured output) ──────────────────────────────────
    yield _event("phase", phase="generate")
    gen_input = [
        SystemMessage(content=GENERATE_PROMPT),
        HumanMessage(content=(
            f"【用户需求】\n{requirement}\n\n"
            f"【测试类型】{brief.test_type}\n【目标模块】{brief.module}\n\n"
            f"【研究数据】\n{research_text or '(无)'}\n\n"
            "请输出结构化的测试套件。"
        )),
    ]
    try:
        suite: AgentSuiteOutput = await ainvoke_structured(
            llm_generate, AgentSuiteOutput, gen_input, timeout=GENERATE_TIMEOUT_S,
        )
    except Exception as e:
        logger.exception("generate stage failed")
        msg = f"{type(e).__name__}: {e}" if str(e) else type(e).__name__
        yield _event("error", stage="generate", message=msg[:500])
        return

    # ── 4. VALIDATE + one bounded self-repair ────────────────────────────
    yield _event("phase", phase="validate")
    validation = await _full_validation(suite.to_file_dicts(), brief.test_type, suite.module)
    yield _event("validation", valid=validation["valid"], errors=validation["errors"])

    if not validation["valid"]:
        yield _event("phase", phase="repair")
        # G7: 端点类错误注入真实端点清单 —— 只给"你错了"模型会换个幻觉变体
        # （实测 dhcp repair 从 scope 变 scopes），给清单把它变成选择题。
        ep_hint = ""
        if brief.test_type == "api" and any(
                "not in firewall_endpoints" in e for e in validation["errors"]):
            endpoints_txt = await list_module_endpoints(suite.module)
            if endpoints_txt:
                ep_hint = ("\n\n目标模块在 firewall_endpoints 库中的真实端点清单"
                           "（method/endpoint 必须从中逐字选取）:\n" + endpoints_txt)
        repair_input = gen_input + [
            AIMessage(content=json.dumps(suite.model_dump(), ensure_ascii=False)),
            HumanMessage(content=(
                "上面生成的套件未通过静态校验，错误如下，请只修正这些问题后重新输出完整套件:\n"
                + "\n".join(validation["errors"][:10]) + ep_hint
            )),
        ]
        try:
            # Use a separate var: if repair fails or returns junk, keep the
            # original suite so the done event still carries a valid object
            # (surfaced as a draft with valid=false) instead of crashing on
            # None at `suite.summary` / `suite.to_file_dicts()`.
            repaired = await ainvoke_structured(
                llm_repair, AgentSuiteOutput, repair_input, timeout=GENERATE_TIMEOUT_S,
            )
            new_validation = await _full_validation(
                repaired.to_file_dicts(), brief.test_type, repaired.module)
            yield _event("validation", valid=new_validation["valid"],
                         errors=new_validation["errors"], repaired=True)
            if repaired is not None:
                suite = repaired
                validation = new_validation
        except Exception as e:
            logger.exception("self-repair stage failed")
            msg = f"{type(e).__name__}: {e}" if str(e) else type(e).__name__
            yield _event("warning", stage="repair",
                         message=f"{msg}（保留首次生成结果，标记为校验未通过）"[:300])

    # ── 5. DONE ──────────────────────────────────────────────────────────
    yield _event(
        "done",
        summary=suite.summary,
        test_type=suite.test_type,
        module=suite.module,
        files=suite.to_file_dicts(),
        manifest=suite.manifest.model_dump(),
        valid=validation["valid"],
        framework_commit=fw_commit,
        tool_trace=tool_trace,
    )


# ── Phase 4: failure-driven repair loop ──────────────────────────────

REPAIR_PROMPT = """\\
你是 SonicOS 防火墙测试套件修复器。根据【Worker pytest 失败输出】修复套件使其通过。

修复规则:
- 优先修改 YAML 用例数据(payload / expected_status / expected_fields / teardown)，
  与失败输出中的真实响应对照；不确定时倾向放宽 expected_fields 而不是收紧。
- 只有 Python wrapper 存在语法/结构错误时才修改它，且保持固定模板结构不变。
- 禁止臆造端点或 helper；失败输出中可见的真实响应字段可直接写入 expected_fields。
- 资源前缀保持不变；文件名与 manifest.json 中的路径保持不变。
- 修改后文件必须完整可运行，禁止占位符。
- summary 用一句中文说明修复内容。

输出与生成阶段相同 schema 的完整结构化套件。
"""


async def run_repair_events(
    suite_name: str,
    files: list[dict],
    manifest: dict | None,
    fail_exit_code: int,
    fail_stdout: str,
    fail_stderr: str,
) -> AsyncIterator[dict]:
    """Repair loop: failed Worker run -> AI fix -> validated new draft files.

    Event-driven like run_generation_events, but the endpoint persists the
    result as a new GeneratedSuiteVersion (user reviews before sync/run).
    """
    # Repair diagnoses real pytest failures and edits YAML — keep high depth.
    llm = get_llm(reasoning_effort=EFFORT_REPAIR)
    yield _event("phase", phase="repair")

    current = json.dumps({"files": files, "manifest": manifest}, ensure_ascii=False)
    fail_text = (
        (fail_stdout or "")[-8000:]
        + "\n[stderr]\n" + (fail_stderr or "")[-4000:]
    )
    messages = [
        SystemMessage(content=REPAIR_PROMPT),
        HumanMessage(content=(
            f"【套件】{suite_name}\n\n"
            f"【当前文件】\n{current}\n\n"
            f"【pytest 失败输出】exit_code={fail_exit_code}\n{fail_text}"
        )),
    ]
    try:
        suite: AgentSuiteOutput = await ainvoke_structured(
            llm, AgentSuiteOutput, messages, timeout=GENERATE_TIMEOUT_S,
        )
    except Exception as e:
        logger.exception("repair stage failed")
        msg = f"{type(e).__name__}: {e}" if str(e) else type(e).__name__
        yield _event("error", stage="repair", message=msg[:500])
        return

    validation = validate_files(suite.to_file_dicts())
    yield _event("validation", valid=validation["valid"], errors=validation["errors"])

    if not validation["valid"]:
        # one bounded retry, mirroring the generation self-repair pass
        try:
            suite = await ainvoke_structured(llm, AgentSuiteOutput, messages + [
                AIMessage(content=json.dumps(suite.model_dump(), ensure_ascii=False)),
                HumanMessage(content=(
                    "上面修复后的套件未通过静态校验，错误如下，只修正这些问题后"
                    "重新输出完整套件:\n" + "\n".join(validation["errors"][:10])
                )),
            ], timeout=GENERATE_TIMEOUT_S)
            validation = validate_files(suite.to_file_dicts())
            yield _event("validation", valid=validation["valid"],
                         errors=validation["errors"], repaired=True)
        except Exception as e:
            logger.exception("repair retry stage failed")
            msg = f"{type(e).__name__}: {e}" if str(e) else type(e).__name__
            yield _event("warning", stage="repair_retry", message=msg[:300])

    yield _event(
        "done",
        summary=suite.summary,
        test_type=suite.test_type,
        module=suite.module,
        files=suite.to_file_dicts(),
        manifest=suite.manifest.model_dump(),
        valid=validation["valid"],
    )
