"""MCP-style tool set for the test-suite generation agent (Phase 2).

Tools are LangChain StructuredTools. DB-backed tools open their own short-lived
async session so LangGraph's parallel tool execution never shares one session
(SQLAlchemy async sessions do not allow concurrent operations).

Writing a suite to the DB is deliberately NOT exposed as a tool: persistence
is a deterministic post-step performed by the endpoint after structured output.
"""
from __future__ import annotations

import ast
import json
from typing import Optional

import yaml
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core import rag
from app.core.database import AsyncSessionLocal
from app.core.framework_source import get_default_source
from app.models.automation import KnowledgeEntry
from app.models.firewall_api import FirewallEndpoint


class EndpointQueryArgs(BaseModel):
    module: str = Field(description="SonicOS module, e.g. interfaces, zones, address_objects")
    method: Optional[str] = Field(default=None, description="Optional HTTP method filter")


class FrameworkSearchArgs(BaseModel):
    query: str = Field(description="Natural-language description of the framework API/fixture needed")
    module: Optional[str] = Field(default=None, description="Optional module metadata filter")
    layer: Optional[str] = Field(default=None, description="Optional layer: source/api/cli/ui/fixture")
    k: int = Field(default=4, ge=1, le=8)


class RulesArgs(BaseModel):
    test_module: str = Field(default="api", description="Rule family: api / cli / ui / functional")


class ValidateFilesArgs(BaseModel):
    files_json: str = Field(description='JSON array of {"name","language","content"} to validate')


_REQUIRED_CASE_FIELDS = {"id", "title", "steps", "result", "marks",
                         "method", "endpoint", "expected_status"}


def validate_files(files: list) -> dict:
    """Pure static validation (YAML cases + Python + manifest). No network."""
    errors, warnings = [], []
    # G4: 顶层容器类型守卫 —— LLM 常用 {"files": [...]} 对象包装或直接传字符串，
    # 与下方 case 值守卫同型：报错而非 AttributeError 崩溃。
    if not isinstance(files, list):
        return {"valid": False,
                "errors": [f"files must be a list of file dicts, got {type(files).__name__}"],
                "warnings": []}
    for f in files:
        if not isinstance(f, dict):
            errors.append(f"file entry must be a dict, got {type(f).__name__}")
            continue
        name, content = f.get("name", ""), f.get("content", "")
        if name.endswith((".yaml", ".yml")):
            try:
                data = yaml.safe_load(content)
                if not isinstance(data, dict):
                    errors.append(f"{name}: top level must be case_id -> case mapping")
                    continue
                for cid, case in data.items():
                    # Validator must never crash on malformed LLM output:
                    # a case value must itself be a mapping. A str/list here
                    # usually means the model emitted `cases: [...]` instead
                    # of a top-level case_id -> case map.
                    if not isinstance(case, dict):
                        errors.append(
                            f"{name}/{cid}: each case must be a mapping of "
                            f"fields, got {type(case).__name__}: {str(case)[:80]}"
                        )
                        continue
                    missing = _REQUIRED_CASE_FIELDS - set(case)
                    if missing:
                        errors.append(f"{name}/{cid}: missing {sorted(missing)}")
                    if case.get("id") and case["id"] != cid:
                        errors.append(f"{name}/{cid}: id '{case['id']}' != key")
            except yaml.YAMLError as e:
                errors.append(f"{name}: YAML error: {str(e)[:160]}")
        elif name.endswith(".py"):
            try:
                ast.parse(content)
            except SyntaxError as e:
                errors.append(f"{name}: Python syntax error: {e}")
        elif name == "manifest.json":
            try:
                m = json.loads(content)
                for req in ("module", "framework", "test_file"):
                    if req not in m:
                        errors.append(f"manifest.json: missing '{req}'")
            except json.JSONDecodeError as e:
                errors.append(f"manifest.json: {e}")
    return {"valid": not errors, "errors": errors, "warnings": warnings}


def _endpoint_in_library(gen_ep: str, lib_eps: set) -> bool:
    """生成端点与库端点逐段对齐：{...} 模板段通配，其余段必须相等。"""
    g = gen_ep.strip().removeprefix("/api").split("/")
    for lib in lib_eps:
        l = lib.strip().removeprefix("/api").split("/")
        if len(g) == len(l) and all(
                ls.startswith("{") or gs == ls for gs, ls in zip(g, l)):
            return True
    return False


async def list_module_endpoints(module: str, limit: int = 30) -> str:
    """G7: 返回该模块库中真实端点清单（repair 注入用——让模型从清单选，
    而不是再猜一次；实测只给"你错了"时 repair 会换个幻觉变体）。
    模块名用包含式匹配（classify 自由文本，实测 dhcp → "dhcp_scopes"）。"""
    def _norm(s: str) -> str:
        return (s or "").lower().replace("_", "").replace("-", "").replace(" ", "")

    try:
        async with AsyncSessionLocal() as db:
            rows = (await db.execute(
                select(FirewallEndpoint.method, FirewallEndpoint.endpoint,
                       FirewallEndpoint.module)
                .where(FirewallEndpoint.is_active == True)  # noqa: E712
            )).all()
    except Exception:
        return ""
    q = _norm(module)
    hits = sorted({(m.upper(), e) for m, e, mod in rows
                   if m and e and mod and (q in _norm(mod) or _norm(mod) in q)})
    if not q or not hits:
        return ""
    return "\n".join(f"{m} {e}" for m, e in hits[:limit])


async def check_endpoints_against_library(files: list, module: str) -> list[str]:
    """G5: 生成期端点真实性校验 —— YAML case 的 method/endpoint 必须在
    firewall_endpoints 库中存在，拦截 LLM 端点幻觉（如 dhcp-server 幻觉成
    dhcp/server/scope）。errors 并入 validation 触发 repair，把 EV-01 从
    事后评测指标前置为生成期拦截器。

    放行策略（不误伤）：库中该模块无任何 active 端点 / DB 异常时返回空，
    交由静态校验与评测层把关；仅 api 类套件由调用方决定是否启用。
    """
    cases: list[dict] = []
    for f in files or []:
        if not isinstance(f, dict) or not str(f.get("name", "")).endswith((".yaml", ".yml")):
            continue
        try:
            data = yaml.safe_load(f.get("content") or "")
        except yaml.YAMLError:
            continue
        if isinstance(data, dict):
            cases.extend(c for c in data.values() if isinstance(c, dict))
    cited = [((c.get("method") or "").upper(), c.get("endpoint") or "") for c in cases]
    cited = [(m, e) for m, e in cited if m and e]
    if not cited:
        return []

    try:
        async with AsyncSessionLocal() as db:
            rows = (await db.execute(
                select(FirewallEndpoint.method, FirewallEndpoint.endpoint,
                       FirewallEndpoint.module)
                .where(FirewallEndpoint.is_active == True)  # noqa: E712
            )).all()
    except Exception:
        return []  # 校验基础设施故障不阻断主链路
    known: dict[str, set] = {}  # METHOD -> {endpoint}
    modules: set[str] = set()
    for m, e, mod in rows:
        known.setdefault((m or "").upper(), set()).add(e)
        if mod:
            modules.add(mod)

    def _norm_mod(s: str) -> str:
        return s.lower().replace("_", "").replace("-", "").replace(" ", "")

    # 模块存在性用包含式匹配：suite.module 来自 classify 自由文本
    # （实测 dhcp → "dhcp_scopes"），精确匹配会静默绕过校验。
    if module:
        q = _norm_mod(module)
        if not any(q in _norm_mod(lib_m) or _norm_mod(lib_m) in q for lib_m in modules):
            return []  # 库中确实无相关模块，无从比对（交由评测层把关）

    errors = []
    for m, ep in cited:
        lib = known.get(m)
        if not lib or not _endpoint_in_library(ep, lib):
            errors.append(
                f"endpoint not in firewall_endpoints library: {m} {ep} "
                f"(must be copied verbatim from search_endpoints research data)")
    return errors


def build_tools() -> list[StructuredTool]:
    """Create the read-only research/validation tool set."""

    async def search_endpoints(module: str, method: Optional[str] = None) -> str:
        """Look up REAL captured SonicOS REST endpoints for a module.

        Returns method, path, expected status and request bodies. Call before
        writing API cases so method/path/payload come from the captured library.
        """
        async with AsyncSessionLocal() as db:
            q = select(FirewallEndpoint).where(
                FirewallEndpoint.is_active == True,  # noqa: E712
                FirewallEndpoint.module.ilike(f"%{module}%"),
            )
            if method:
                q = q.where(FirewallEndpoint.method == method.upper())
            q = q.order_by(FirewallEndpoint.endpoint, FirewallEndpoint.method).limit(30)
            rows = (await db.execute(q)).scalars().all()
            if not rows:
                q2 = select(FirewallEndpoint).where(
                    FirewallEndpoint.is_active == True,  # noqa: E712
                    FirewallEndpoint.endpoint.ilike(f"/api/sonicos/{module}%"),
                ).order_by(FirewallEndpoint.endpoint).limit(30)
                rows = (await db.execute(q2)).scalars().all()
        if not rows:
            return f"No endpoints found for module '{module}'."
        lines = [f"Found {len(rows)} endpoints for '{module}':"]
        for ep in rows:
            line = f"- {ep.method} {ep.endpoint}"
            if ep.status_code:
                line += f" -> {ep.status_code}"
            if ep.request_body:
                line += f"\n    request_body: {json.dumps(ep.request_body, ensure_ascii=False)[:400]}"
            lines.append(line)
        return "\n".join(lines)

    def search_framework_knowledge(query: str, module: Optional[str] = None,
                                   layer: Optional[str] = None, k: int = 4) -> str:
        """Semantic RAG search over test_framework source, fixtures and examples.

        Find real resource classes, CRUDBaseTest helpers, conftest fixtures,
        wrapper templates and example YAML cases before generating.
        """
        try:
            docs = rag.search(query, k=k, module=module or None, layer=layer or None)
        except Exception as e:
            return f"RAG search unavailable: {e}"
        if not docs:
            return "No relevant framework snippets found."
        return "\n\n".join(
            f"### {d.metadata.get('source','?')} ({d.metadata.get('kind','?')})\n{d.page_content[:1200]}"
            for d in docs
        )

    async def load_generation_rules(test_module: str = "api") -> str:
        """Load active user-defined generation/validation rules from the KB."""
        async with AsyncSessionLocal() as db:
            q = select(KnowledgeEntry).where(
                KnowledgeEntry.test_module == test_module,
                KnowledgeEntry.is_active == True,  # noqa: E712
                KnowledgeEntry.applies_to.in_(["method2", "both"]),
            ).order_by(KnowledgeEntry.sort_order, KnowledgeEntry.id)
            rows = (await db.execute(q)).scalars().all()
        if not rows:
            return "No custom rules defined; use built-in framework conventions."
        return "\n\n".join(f"### {r.title}\n{r.content}" for r in rows)

    def validate_generated_files(files_json: str) -> str:
        """Static validation of generated YAML/Python/manifest files."""
        try:
            files = json.loads(files_json)
        except json.JSONDecodeError as e:
            return json.dumps({"valid": False, "errors": [f"files_json invalid: {e}"]})
        return json.dumps(validate_files(files), ensure_ascii=False)

    def get_framework_status() -> str:
        """Return the current test_framework commit fingerprint + path."""
        snap = get_default_source().checkout()
        return json.dumps({"path": snap.path, "commit": snap.commit,
                           "version": snap.version, "file_count": snap.file_count})

    return [
        StructuredTool.from_function(coroutine=search_endpoints, args_schema=EndpointQueryArgs,
                                     name="search_endpoints",
                                     description="Query captured SonicOS REST endpoints (real method/path/body) for a module."),
        StructuredTool.from_function(func=search_framework_knowledge, args_schema=FrameworkSearchArgs,
                                     name="search_framework_knowledge",
                                     description="Semantic RAG search over test_framework source, fixtures, helpers and examples."),
        StructuredTool.from_function(coroutine=load_generation_rules, args_schema=RulesArgs,
                                     name="load_generation_rules",
                                     description="Load active user-defined API/CLI/UI generation rules from the knowledge base."),
        StructuredTool.from_function(func=validate_generated_files, args_schema=ValidateFilesArgs,
                                     name="validate_generated_files",
                                     description="Static validation of generated YAML/Python/manifest files."),
        StructuredTool.from_function(func=get_framework_status,
                                     name="get_framework_status",
                                     description="Get current test_framework commit fingerprint and path."),
    ]
