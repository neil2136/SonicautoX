"""Phase 7 — Automation AI module (conversations, scripts, executions, workers, etc.)"""
import uuid
import asyncio
from datetime import datetime, timezone
from typing import Optional, Any

from pydantic import BaseModel
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, func as sqlfunc

from app.core.database import get_db
from app.api.v1.deps import get_current_user
from app.models.user import User
from app.models.automation import (
    Conversation, Message, Script, ScriptTemplate, Product,
    Execution, StepExecution, Worker, SuiteIssue, Schedule, TestData,
    KnowledgeEntry,
)
from app.api.v1.schemas.automation import (
    ConversationCreate, ConversationPatch, ConversationRead,
    MessageCreate, MessageRead, MessageCodePatch,
    ScriptCreate, ScriptPatch, ScriptRead, ScriptConvertRequest, ScanFolderRequest,
    TemplateCreate, TemplateRead,
    ProductCreate, ProductPatch, ProductRead,
    ExecutionRead, RunOnTestbedRequest, RunSSHRequest, AutoFixRequest,
    WorkerRegister, WorkerRead, WorkerHeartbeat, StepResult,
    SuiteIssuePatch, SuiteIssueRead,
    SchedulePatch, ScheduleRead,
    TestDataCreate, TestDataPatch, TestDataRead,
    WorkflowGenerateRequest, WorkflowMatchContainersRequest,
    GitCommitRequest, GitRemoteRequest,
    PredictionRequest, DiscoveryAnalyzeRequest, DiscoveryScanRequest,
    KnowledgeEntryCreate, KnowledgeEntryPatch, KnowledgeEntryRead,
)
from app.core import ai_client

import logging

logger = logging.getLogger("automation.sse")

router = APIRouter()

# ─────────────────────────── CONVERSATIONS ────────────────────────────────────

@router.get("/automation/conversations", response_model=list[ConversationRead])
async def list_conversations(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Conversation).where(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc().nullslast())
    )
    return result.scalars().all()


@router.post("/automation/conversations", response_model=ConversationRead)
async def create_conversation(
    body: ConversationCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = Conversation(**body.model_dump(), user_id=current_user.id)
    db.add(conv)
    await db.commit()
    await db.refresh(conv)
    return conv


@router.get("/automation/conversations/{conv_id}", response_model=ConversationRead)
async def get_conversation(
    conv_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = await db.get(Conversation, conv_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")
    return conv


@router.patch("/automation/conversations/{conv_id}", response_model=ConversationRead)
async def patch_conversation(
    conv_id: int,
    body: ConversationPatch,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = await db.get(Conversation, conv_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(conv, k, v)
    await db.commit()
    await db.refresh(conv)
    return conv


@router.delete("/automation/conversations/{conv_id}", status_code=204)
async def delete_conversation(
    conv_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = await db.get(Conversation, conv_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")
    await db.delete(conv)
    await db.commit()


@router.get("/automation/conversations/{conv_id}/messages", response_model=list[MessageRead])
async def get_conversation_messages(
    conv_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Message).where(Message.conversation_id == conv_id).order_by(Message.created_at)
    )
    return result.scalars().all()


@router.post("/automation/conversations/{conv_id}/messages", response_model=MessageRead)
async def send_message(
    conv_id: int,
    body: MessageCreate,
    stream: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = await db.get(Conversation, conv_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")

    # Store user message
    user_msg = Message(
        conversation_id=conv_id,
        role="user",
        content=body.content,
    )
    db.add(user_msg)
    await db.commit()
    await db.refresh(user_msg)

    # Build history for GLM
    history_result = await db.execute(
        select(Message).where(Message.conversation_id == conv_id).order_by(Message.created_at)
    )
    history = history_result.scalars().all()
    glm_messages = [{"role": m.role, "content": m.content or ""} for m in history]

    # Detect generate mode from context_hint or from message content pattern [测试类型: XXX]
    generate_mode = None
    if body.context_hint and body.context_hint.startswith("GENERATE:"):
        generate_mode = body.context_hint.split(":", 1)[1].strip().lower()
    if not generate_mode and body.content:
        import re as _re
        _type_match = _re.search(r"\[测试类型[：:]\s*(API|CLI|Functional|UI)\]", body.content, _re.IGNORECASE)
        if _type_match:
            generate_mode = _type_match.group(1).strip().lower()
    # Auto-detect API generate mode: if message contains a /sonicos/ endpoint path,
    # treat as API generate mode so user doesn't need the [测试类型: API] prefix
    if not generate_mode and body.content:
        import re as _re2
        if _re2.search(r'/(?:api/)?sonicos/\S+', body.content, _re2.IGNORECASE):
            generate_mode = "api"

    if generate_mode:
        # ── Build KB section from DB ────────────────────────────────────────────
        _kb_section = ""
        try:
            _kb_entries = await _load_knowledge(db, test_module="api", applies_to="method2")
            _kb_section = _format_knowledge_for_prompt(_kb_entries)
        except Exception:
            pass  # DB not ready yet, use hardcoded fallback below

        # ── Auto-lookup endpoint data from firewall_endpoints table ─────────────
        _endpoint_section = ""
        if generate_mode == "api":
            try:
                _endpoint_section = await _lookup_endpoints_for_prompt(db, body.content or "")
            except Exception:
                pass

        if generate_mode == "api":
            # ── API mode: YAML-driven pair (wrapper .py + _cases.yaml) ────────
            system_prompt = f"""\
You are a SonicOS firewall API test case generator for the test_framework project.
When the user describes an API test requirement, generate TWO files:
1. A YAML cases file following the exact format of the knowledge base rules below
2. A fixed Python wrapper that loads the YAML cases via parametrize

Test type: API

**YOUR RESPONSE MUST START WITH A CHINESE SENTENCE ON THE VERY FIRST LINE.**

FRAMEWORK ROOT: /home/test/sonicauto/test_framework/
AUTH: SonicOSAPI uses POST /sonicos/auth {{"override":false,"snwl":true}} + Bearer token.
ENV FILE: .env contains FIREWALL_HOST=10.8.105.173 (X1 WAN)

{_endpoint_section}
{_kb_section if _kb_section else '''
## SonicOS API 规则
- POST/PUT/PATCH payload 必须使用资源数组包装：{ "<resource_key>": [{ <fields> }] }
- 不存在资源返回 400（E_NO_MATCH），不是 404
- GET by name/uuid 必须使用真实存在的内置资源名（LAN/WAN/DMZ 等）
- reporting/* 端点响应为裸 list，无 status 包装
- teardown.endpoint 以 /sonicos/ 开头（去掉 /api 前缀）
- setup 和 teardown 使用规则见代码示例
'''}

YAML CASES FORMAT (each case must follow this exactly):
```yaml <feature>_cases.yaml
<case_id>:
  id: "<case_id>"
  title: "<中文描述>"
  initial: "<前置条件，中文，单行>"
  steps:
    - "<步骤1>"
    - "<步骤2>"
  result: "<预期结果，中文>"
  marks: [smoke, parallel_safe]
  method: "GET"
  endpoint: "/api/sonicos/<resource>"
  expected_status: 200
  expected_fields:
    status.success: true
  setup:
    method: "POST"
    endpoint: "/api/sonicos/<resource>"
    payload:
      <resource_key>:
        - name: "test_item"
  teardown:
    method: "DELETE"
    endpoint: "/sonicos/<resource>/name/test_item"
```

PYTHON WRAPPER FORMAT (fixed template — AI fills in class name and yaml filename only):
```python tests/api/<subpath>/test_<feature>.py
import pytest
from tests.api.bin.api_helpers import CRUDBaseTest, load_cases


class Test<FeaturePascalCase>(CRUDBaseTest):
    @pytest.mark.parametrize("case", load_cases("<module>", "<feature>_cases.yaml"))
    def test_case(self, case, fw, teardown_registry):
        self.execute_case(getattr(fw, "<module>"), case, teardown_registry)
```

MANIFEST FORMAT:
```json manifest.json
{{"module": "<module>", "framework": true, "test_file": "tests/api/<subpath>/test_<feature>.py", "yaml_file": "tests/api/data/<module>/<feature>_cases.yaml"}}
```

OUTPUT FORMAT — follow this EXACTLY:

为 X2 接口配置 DMZ zone 并验证配置结果的 API 测试。
```yaml interfaces_x2_dmz_cases.yaml
[complete yaml cases here]
```
```python tests/api/interfaces/test_interfaces_x2_dmz.py
[python wrapper here]
```
```json manifest.json
{{"module": "interfaces", "framework": true, "test_file": "tests/api/interfaces/test_interfaces_x2_dmz.py", "yaml_file": "tests/api/data/interfaces/interfaces_x2_dmz_cases.yaml"}}
```

RULES:
- Line 1 MUST be a Chinese sentence (one line, no markdown, no ```) summarizing what this test does.
- Generate at least 3 YAML cases: 1 GET positive, 1 POST/PUT positive, 1 negative (400 on non-existent resource).
- The Python wrapper is a FIXED template — do NOT add any test logic inside it.
- yaml filename in load_cases() must match the yaml file block name above.
- FORBIDDEN: # omitted, # placeholder, <...>, incomplete blocks, explanation after code blocks.
"""
        else:
            # ── Non-API modes: original self-contained Python code ─────────────
            system_prompt = f"""\
You are a pytest code generator for SonicWall firewall test automation.
Generate a complete, runnable test case for the test_framework project.
Test type: {generate_mode.upper()}

**YOUR RESPONSE MUST START WITH A CHINESE SENTENCE ON THE VERY FIRST LINE.**
**DO NOT start with ``` or any code block. The FIRST line must be plain Chinese text.**

FRAMEWORK ROOT: /home/test/sonicauto/test_framework/
AUTH: SonicOSAPI uses POST /sonicos/auth {{"override":false,"snwl":true}} + Bearer token.
FIXTURES (from root conftest.py): sonicos_api, auth_token, config, sonicos_cli
ENV FILE: .env contains FIREWALL_HOST=10.8.105.173 (X1 WAN)
FILE PATH: tests/{generate_mode}/test_<feature>.py

COMMIT RULE (CRITICAL): After ANY PUT/POST/DELETE that modifies firewall config, you MUST call
  sonicos_api.post_pending_config()
immediately after to commit the change. Without this call the change is staged but NOT applied.
The GET verification step must come AFTER post_pending_config(), otherwise it reads stale config.

CLI tests → inherit BaseCLITest, use @pytest.mark.cli
```python tests/cli/test_example.py
import pytest
import allure
from tests.cli.bin.cli_helpers import BaseCLITest

@pytest.mark.cli
class TestInterfaceCLI(BaseCLITest):
    def test_configure_x3_cli(self, sonicos_cli, config):
        cmds = ["configure terminal", "interface X3", "ip-assignment zone LAN", "commit", "end", "exit"]
        out = self.execute_cli_commands(sonicos_cli, cmds)
        self.verify_cli_output(out, expected_patterns=["X3"])
        self.attach_cli_output_to_allure(out)
```

Functional tests → inherit BaseFunctionalTest, use @pytest.mark.functional
```python tests/functional/test_example.py
import pytest
import allure
from src.firewall.sonicos_api import SonicOSAPI
from tests.functional.bin.functional_helpers import BaseFunctionalTest

@pytest.mark.functional
class TestLanWanFlow(BaseFunctionalTest):
    def test_connectivity(self, sonicos_api: SonicOSAPI, auth_token: str, config):
        out, err = self.execute_ssh_command(config.LAN_HOST, config.LAN_USERNAME, config.LAN_PASSWORD, "ping -c3 8.8.8.8")
        assert err is None and "0% packet loss" in out
```

UI tests → inherit BaseUITest, use @pytest.mark.ui
```python tests/ui/test_example.py
import pytest
import allure
from playwright.sync_api import sync_playwright
from tests.ui.bin.ui_helpers import BaseUITest
from tests.ui.bin.fw_pages import FWPage

@pytest.mark.ui
class TestInterfacePage(BaseUITest):
    def test_edit_interface(self, config):
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            _, page = self.create_browser_context(browser)
            fw = FWPage(page)
            self.login_to_firewall(fw.login, config.FIREWALL_HOST, config.FIREWALL_USERNAME, config.FIREWALL_PASSWORD)
            browser.close()
```

OUTPUT FORMAT — follow this EXACTLY, including the Chinese sentence on the very first line:

为 X3 接口配置 LAN zone（IP 10.0.3.1/24）并验证配置结果的 {generate_mode.upper()} 测试。
```python tests/{generate_mode}/test_interface_x3_config.py
[complete code here]
```
```json manifest.json
{{"module": "{generate_mode}", "framework": true, "test_file": "tests/{generate_mode}/test_interface_x3_config.py"}}
```

RULES:
- Line 1 MUST be a Chinese sentence (one line, no markdown, no ```) summarizing what this test does.
- Line 2+ are named code blocks only.
- File name: tests/{generate_mode}/test_<feature>.py
- End with manifest.json block.
- FORBIDDEN: # omitted, # placeholder, <...>, incomplete blocks, explanation after code blocks.
"""
    else:
        # ── GUIDE system prompt: conversation only, no code ─────────────────────
        system_prompt = """\
You are SonicAutoX test case assistant. Help the user describe a test case requirement.
Respond ONLY in Chinese.

Your job:
1. If the user hasn't specified a test type (API / CLI / Functional / UI), ask which one.
2. For API test type: the system automatically fetches the request method, request body, and expected status from the API endpoint library. You do NOT ask for these — only ask for:
   - 功能模块（如：接口配置、Zone 配置）
   - 接口路径（如：PUT /sonicos/interfaces/ipv4/name/X4）
   - 测试目标（如：配置为 LAN zone，IP 192.168.4.168/24）
   - 验证方式（如：GET 验证 zone 和 IP）
3. For CLI/UI/Functional test types: ask for any missing fields as before.
4. When the user's description is complete (test type + functional requirements known), reply:
   "信息完备！请点击上方对应的测试类型按钮（API / CLI / Functional / UI），然后将填好的内容重新发送，系统将自动生成测试代码。"

IMPORTANT: Do NOT generate any code. Do NOT ask the user for HTTP method, request body/parameters, or expected HTTP status — those are auto-populated from the endpoint library.
"""

    if stream:
        async def _event_stream():
            chunks = []
            async for chunk in ai_client.chat_stream(glm_messages, system_prompt=system_prompt):
                chunks.append(chunk)
                yield f"data: {chunk}\n\n"
            full_content = "".join(chunks)
            if generate_mode:
                _, full_content = _extract_chinese_summary(full_content)
            # Save assistant message with multi-file JSON
            code, lang = _extract_all_files(full_content)
            if generate_mode and code:
                code = _fix_filenames_from_manifest(code, generate_mode)
            async with db.begin():
                ai_msg = Message(
                    conversation_id=conv_id, role="assistant",
                    content=full_content, code=code, code_language=lang,
                    model_used=ai_client._DEFAULT_MODEL,
                )
                db.add(ai_msg)
            yield "data: [DONE]\n\n"

        return StreamingResponse(_event_stream(), media_type="text/event-stream")

    # Non-stream path
    result = await ai_client.chat(glm_messages, system_prompt=system_prompt)
    full_content = result["content"]
    if generate_mode:
        _, full_content = _extract_chinese_summary(full_content)
    code, lang = _extract_all_files(full_content)
    if generate_mode and code:
        code = _fix_filenames_from_manifest(code, generate_mode)

    ai_msg = Message(
        conversation_id=conv_id,
        role="assistant",
        content=full_content,
        code=code,
        code_language=lang,
        tokens_used=result["usage"]["total_tokens"],
        model_used=result["model"],
    )
    db.add(ai_msg)
    await db.commit()
    await db.refresh(ai_msg)
    return ai_msg


def _extract_code(content: str) -> tuple[str | None, str | None]:
    """Extract first code block from markdown (legacy single-file compat)."""
    import re
    m = re.search(r"```(\w+)?\n(.*?)```", content, re.DOTALL)
    if m:
        return m.group(2).strip(), m.group(1) or "python"
    return None, None


def _extract_chinese_summary(content: str) -> tuple[str, str]:
    """Extract Chinese summary and clean content from AI response.

    GLM sometimes puts the Chinese summary as the first line inside a named code block.
    This function detects that pattern and returns (summary, cleaned_content).
    cleaned_content has summary prepended as a proper first line.
    """
    import re

    # Pattern 1: summary is already the first line (not a code block)
    first_line = content.lstrip().split('\n')[0]
    if first_line and not first_line.startswith('`'):
        # Already has a text summary — return as-is
        return first_line.strip(), content

    # Pattern 2: GLM put summary inside the first named code block header area
    # e.g. ```python tests/api/test_xxx.py\n为...\n\n```python\n...```
    # Extract any Chinese line from within the content
    chinese_line = ""
    for line in content.split('\n'):
        stripped = line.strip()
        if stripped and not stripped.startswith('`') and any('一' <= c <= '鿿' for c in stripped):
            chinese_line = stripped
            break

    if chinese_line:
        # Remove the Chinese line from wherever it appeared inside code blocks
        cleaned = content.replace(chinese_line, '', 1).strip()
        # Re-insert as proper first line
        return chinese_line, chinese_line + '\n' + cleaned

    return "", content


def _fix_filenames_from_manifest(code_json: str, generate_mode: str) -> str:
    """When GLM outputs unnamed code blocks, use manifest.json's test_file to fix the filename.

    Also ensures the test file name follows tests/{module}/test_xxx.py convention.
    """
    import json as _json, re as _re

    try:
        files = _json.loads(code_json)
    except Exception:
        return code_json

    # Find manifest and extract test_file
    manifest = None
    for f in files:
        if f.get("name") == "manifest.json":
            try:
                manifest = _json.loads(f["content"])
            except Exception:
                pass
            break

    # Determine correct test filename
    test_file = None
    if manifest and manifest.get("test_file"):
        test_file = manifest["test_file"]
    else:
        # Guess from content: look for class name
        for f in files:
            if f.get("name") in ("test_suite.py",) and f.get("language") == "python":
                m = _re.search(r"class\s+Test(\w+)", f.get("content", ""))
                if m:
                    snake = _re.sub(r'(?<!^)(?=[A-Z])', '_', m.group(1)).lower()
                    test_file = f"tests/{generate_mode}/test_{snake}.py"
                break

    if not test_file:
        test_file = f"tests/{generate_mode}/test_generated.py"

    # Fix unnamed fallback file
    fixed = []
    for f in files:
        if f.get("name") == "test_suite.py":
            f = {**f, "name": test_file}
        fixed.append(f)

    # Ensure manifest exists with correct values
    has_manifest = any(f.get("name") == "manifest.json" for f in fixed)
    if not has_manifest:
        fixed.append({
            "name": "manifest.json",
            "language": "json",
            "content": _json.dumps({"module": generate_mode, "framework": True, "test_file": test_file}),
        })
    else:
        for f in fixed:
            if f.get("name") == "manifest.json":
                try:
                    m_data = _json.loads(f["content"])
                    m_data.setdefault("framework", True)
                    m_data.setdefault("module", generate_mode)
                    m_data.setdefault("test_file", test_file)
                    f["content"] = _json.dumps(m_data)
                except Exception:
                    pass

    return _json.dumps(fixed, ensure_ascii=False)


def _extract_all_files(content: str) -> tuple[str | None, str]:
    """
    Extract all named code blocks from AI response.

    Matches: ```python conftest.py\\n...```  or  ```json manifest.json\\n...```
    Returns (json_files_str, primary_language).
    json_files_str is a JSON array of {name, language, content}.
    Falls back to single unnamed block wrapped as test_suite.py.
    """
    import re, json as _json
    named = re.findall(
        r'```(\w+)\s+([\w./-]+\.(?:py|yaml|yml|json|sh|robot|txt))\n([\s\S]*?)```',
        content
    )
    if named:
        files = [
            {"name": fname, "language": lang, "content": code.strip()}
            for lang, fname, code in named
        ]
        return _json.dumps(files, ensure_ascii=False), named[0][0]
    # fallback: single anonymous block
    m = re.search(r'```(\w+)?\n([\s\S]*?)```', content)
    if m:
        lang = m.group(1) or "python"
        files = [{"name": "test_suite.py", "language": lang, "content": m.group(2).strip()}]
        return _json.dumps(files, ensure_ascii=False), lang
    return None, "python"


# ── SSH helpers for save-suite and run-ssh ─────────────────────────────────────

import os as _os
import shlex as _shlex

_WORKER_HOST = _os.environ.get("WORKER_HOST", "10.8.106.158")
_WORKER_SSH_USER = _os.environ.get("WORKER_SSH_USER", "root")
_WORKER_SSH_PASS = _os.environ.get("WORKER_SSH_PASS", "password")
_AUTOMATION_BASE = _os.environ.get("AUTOMATION_BASE_PATH", "/home/test/sonicauto/automation")
_WORKER_CONTAINER = _os.environ.get("WORKER_CONTAINER", "linux-pytest-worker")


async def _ssh_write_suite(folder: str, files: list[dict], dest_base: str = None) -> list[str]:
    """Write suite files to worker host via SSH/SFTP. Returns list of written filenames.

    When dest_base is provided and a file's name contains '/', treats name as a relative path
    under dest_base (framework mode). Otherwise writes into {_AUTOMATION_BASE}/{folder}/.
    """
    import asyncssh
    base = dest_base or _AUTOMATION_BASE
    written = []
    async with asyncssh.connect(
        _WORKER_HOST,
        username=_WORKER_SSH_USER,
        password=_WORKER_SSH_PASS,
        known_hosts=None,
        connect_timeout=10,
    ) as conn:
        async with conn.start_sftp_client() as sftp:
            for f in files:
                if dest_base and "/" in f["name"]:
                    # framework mode: name is a relative path like tests/api/test_xxx.py
                    remote_path = f"{base}/{f['name']}"
                    remote_dir = remote_path.rsplit("/", 1)[0]
                else:
                    remote_dir = f"{base}/{folder}"
                    remote_path = f"{remote_dir}/{f['name']}"
                await conn.run(f"mkdir -p {_shlex.quote(remote_dir)}", check=True)
                async with await sftp.open(remote_path, "w") as fp:
                    await fp.write(f["content"])
                written.append(f["name"])
    return written


def _parse_manifest(code_json: str) -> dict | None:
    """Parse manifest.json from Message.code JSON array, returns dict or None."""
    import json as _json
    try:
        for f in _json.loads(code_json or "[]"):
            if f.get("name") == "manifest.json":
                return _json.loads(f["content"])
    except Exception:
        pass
    return None


_FRAMEWORK_BASE = _os.environ.get("TEST_FRAMEWORK_PATH", "/home/test/sonicauto/test_framework")


async def _run_suite_via_ssh(
    execution_id: int,
    output_folder: str,
    env_vars: dict,
    pytest_args: str = "",
    framework_mode: bool = False,
    test_file: str = "",
) -> None:
    """SSH into worker host, run pytest inside container, write result back to Execution."""
    import asyncssh, json as _json
    from app.core.database import AsyncSessionLocal
    from app.models.automation import Execution

    import asyncio
    start = asyncio.get_event_loop().time()
    status = "failed"
    output = ""
    exit_code = 1

    try:
        async with asyncssh.connect(
            _WORKER_HOST,
            username=_WORKER_SSH_USER,
            password=_WORKER_SSH_PASS,
            known_hosts=None,
            connect_timeout=10,
        ) as conn:
            if framework_mode and test_file:
                # Run inside test_framework/ directory so conftest.py + .env are loaded
                cmd = (
                    f"docker exec {_WORKER_CONTAINER} "
                    f"bash -c 'cd {_FRAMEWORK_BASE} && "
                    f"python3 -m pytest {_shlex.quote(test_file)} -v --tb=short {pytest_args} 2>&1'"
                )
                header = (
                    f"[SSH] Host: {_WORKER_HOST}\n"
                    f"[SSH] Mode: test_framework\n"
                    f"[SSH] Working dir: {_FRAMEWORK_BASE}\n"
                    f"[SSH] Command: python3 -m pytest {test_file} -v --tb=short {pytest_args}\n"
                    f"{'─' * 60}\n"
                )
            else:
                suite_path = f"{_AUTOMATION_BASE}/{output_folder}"
                merged_env = {
                    "AUTOMATION_BASE_PATH": _AUTOMATION_BASE,
                    "PYTHONPATH": f"{_AUTOMATION_BASE}/_libs",
                    **{k: str(v) for k, v in env_vars.items() if v is not None},
                }
                env_flags = " ".join(
                    f"-e {_shlex.quote(k)}={_shlex.quote(str(v))}" for k, v in merged_env.items()
                )
                # Try manifest.json ordering first
                manifest_result = await conn.run(
                    f"cat {_shlex.quote(suite_path)}/manifest.json 2>/dev/null"
                )
                target = suite_path + "/"
                if manifest_result.exit_status == 0:
                    try:
                        manifest = _json.loads(manifest_result.stdout)
                        scripts = [s["path"] for s in manifest.get("scripts", [])]
                        if scripts:
                            target = " ".join(f"{suite_path}/{p}" for p in scripts)
                    except Exception:
                        pass

                cmd = (
                    f"docker exec {env_flags} {_WORKER_CONTAINER} "
                    f"python3 -m pytest {target} -v --tb=short {pytest_args} 2>&1"
                )
                display_target = target.strip()
                header = (
                    f"[SSH] Host: {_WORKER_HOST}\n"
                    f"[SSH] Container: {_WORKER_CONTAINER}\n"
                    f"[SSH] Working dir: {suite_path}\n"
                    f"[SSH] Command: python3 -m pytest {display_target} -v --tb=short {pytest_args}\n"
                    f"{'─' * 60}\n"
                )

            result = await conn.run(cmd, timeout=300)
            output = header + (result.stdout or "") + (result.stderr or "")
            exit_code = result.exit_status if result.exit_status is not None else 1
            status = "success" if exit_code == 0 else "failed"
    except asyncssh.misc.DisconnectError as e:
        output = f"SSH disconnected: {e}"
    except Exception as e:
        if "timed out" in str(e).lower():
            output = "SSH execution timed out (300s)"
            exit_code = -1
        else:
            output = f"SSH error: {e}"

    duration = round(asyncio.get_event_loop().time() - start, 2)

    async with AsyncSessionLocal() as db:
        ex = await db.get(Execution, execution_id)
        if ex:
            ex.status = status
            ex.output = output[:50000]
            ex.exit_code = exit_code
            ex.finished_at = datetime.now(timezone.utc)
            await db.commit()


@router.get("/automation/conversations/{conv_id}/executions", response_model=list[ExecutionRead])
async def get_conversation_executions(
    conv_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Execution).where(Execution.conversation_id == conv_id).order_by(Execution.created_at.desc())
    )
    return result.scalars().all()


# ─────────────────────────── MESSAGES ─────────────────────────────────────────

@router.get("/automation/messages/{msg_id}/code")
async def get_message_code(
    msg_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    msg = await db.get(Message, msg_id)
    if not msg:
        raise HTTPException(404, "Message not found")
    return {"code": msg.code, "language": msg.code_language}


@router.patch("/automation/messages/{msg_id}/code")
async def patch_message_code(
    msg_id: int,
    body: MessageCodePatch,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    msg = await db.get(Message, msg_id)
    if not msg:
        raise HTTPException(404, "Message not found")
    msg.code = body.code
    if body.code_language:
        msg.code_language = body.code_language
    await db.commit()
    return {"ok": True}


@router.post("/automation/messages/{msg_id}/commit")
async def commit_message_code(
    msg_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    msg = await db.get(Message, msg_id)
    if not msg:
        raise HTTPException(404, "Message not found")
    if not msg.code:
        raise HTTPException(400, "No code in this message")
    # Save as Script
    script = Script(
        name=f"Script from message {msg_id}",
        content=msg.code,
        script_type=msg.code_language or "python",
        created_by=current_user.id,
    )
    db.add(script)
    await db.commit()
    await db.refresh(script)
    return {"script_id": script.id, "ok": True}


@router.post("/automation/messages/{msg_id}/execute", response_model=ExecutionRead)
async def execute_message(
    msg_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    msg = await db.get(Message, msg_id)
    if not msg:
        raise HTTPException(404, "Message not found")
    execution = Execution(
        message_id=msg_id,
        conversation_id=msg.conversation_id,
        status="pending",
        triggered_by=current_user.id,
    )
    db.add(execution)
    await db.commit()
    await db.refresh(execution)
    return execution


@router.post("/automation/messages/{msg_id}/run-on-testbed", response_model=ExecutionRead)
async def run_message_on_testbed(
    msg_id: int,
    body: RunOnTestbedRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    msg = await db.get(Message, msg_id)
    if not msg:
        raise HTTPException(404, "Message not found")

    output_folder = body.output_folder or f"conv_{msg.conversation_id}"

    execution = Execution(
        message_id=msg_id,
        conversation_id=msg.conversation_id,
        testbed_id=body.testbed_id,
        worker_id=body.worker_id,
        status="queued",
        triggered_by=current_user.id,
    )
    db.add(execution)
    await db.commit()
    await db.refresh(execution)

    # Determine queue name from worker zone
    queue_name = "linux_pytest_lan"
    if body.worker_id:
        w_result = await db.execute(
            select(Worker).where(Worker.worker_id == body.worker_id)
        )
        worker_rec = w_result.scalar_one_or_none()
        if worker_rec and worker_rec.network_zone:
            parts = ["linux", "pytest"]
            if worker_rec.network_zone:
                parts.append(worker_rec.network_zone)
            queue_name = "_".join(parts)

    # For test_framework mode, resolve to absolute path so worker finds the file
    mq_test_suite = output_folder
    mq_cwd = None
    manifest_mq = _parse_manifest(msg.code)
    if manifest_mq and manifest_mq.get("framework") and manifest_mq.get("test_file"):
        mq_test_suite = f"{_FRAMEWORK_BASE}/{manifest_mq['test_file']}"
        mq_cwd = _FRAMEWORK_BASE

    job = {
        "job_id": str(uuid.uuid4()),
        "test_suite": mq_test_suite,
        "testbed_id": body.testbed_id,
        "execution_id": execution.id,
        "triggered_by": current_user.username,
        "script_type": "pytest",
        **({"cwd": mq_cwd} if mq_cwd else {}),
    }
    try:
        from app.core.rabbitmq import publish_job
        await publish_job(queue_name, job)
    except Exception as e:
        execution.output = f"RabbitMQ publish failed: {e}"
        execution.status = "failed"
        await db.commit()

    return execution


@router.post("/automation/messages/{msg_id}/save-suite")
async def save_suite(
    msg_id: int,
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    import json as _json
    msg = await db.get(Message, msg_id)
    if not msg:
        raise HTTPException(404, "Message not found")
    if not msg.code:
        raise HTTPException(400, "No code in this message")

    # Parse file list (Phase C format: JSON array)
    try:
        files = _json.loads(msg.code)
        if not isinstance(files, list):
            raise ValueError
    except (ValueError, TypeError):
        # Legacy single-file fallback
        files = [{"name": "test_suite.py", "language": msg.code_language or "python", "content": msg.code}]

    folder = (body or {}).get("output_folder") or f"conv_{msg.conversation_id}"
    target_module = (body or {}).get("target_module")  # "api"|"cli"|"functional"|"ui"|None
    custom_base = (body or {}).get("custom_base_name")  # e.g. "x3_interfaces_config"

    if target_module:
        # Framework mode: write into test_framework/, skip manifest.json
        fw_files = [f for f in files if f.get("name") != "manifest.json"]

        # Rename files when custom_base_name is provided
        test_file_path = None
        if custom_base:
            import re as _re2
            safe_base = _re2.sub(r'[^a-zA-Z0-9_]', '_', custom_base)
            # Derive subpath from target_module (e.g. "api/interfaces" → sub="interfaces")
            module_parts = target_module.strip("/").split("/")
            sub = "/".join(module_parts[1:]) if len(module_parts) > 1 else module_parts[0]
            py_name = f"tests/{target_module}/test_{safe_base}.py"
            yaml_name = f"tests/api/data/{sub}/{safe_base}_cases.yaml"
            test_file_path = py_name
            import json as _json2, re as _re3
            # yaml basename used inside load_cases() in the .py wrapper
            yaml_basename = f"{safe_base}_cases.yaml"

            renamed = []
            for f in fw_files:
                fname = f.get("name", "")
                if fname.endswith(".py") and "test_" in fname:
                    # Patch load_cases() call to use the new yaml filename
                    new_content = _re3.sub(
                        r'(load_cases\s*\([^,]+,\s*")[^"]+(")',
                        lambda m: m.group(1) + yaml_basename + m.group(2),
                        f.get("content", ""),
                    )
                    renamed.append({**f, "name": py_name, "content": new_content})
                elif fname.endswith(".yaml") or fname.endswith(".yml"):
                    renamed.append({**f, "name": yaml_name})
                else:
                    renamed.append(f)
            fw_files = renamed
            # Update manifest in the files list and persist to msg.code
            updated_files = []
            for f in files:
                if f.get("name") == "manifest.json":
                    try:
                        mdata = _json2.loads(f.get("content", "{}"))
                        mdata["test_file"] = py_name
                        mdata["yaml_file"] = yaml_name
                        mdata["framework"] = True
                        updated_files.append({**f, "content": _json2.dumps(mdata, ensure_ascii=False)})
                    except Exception:
                        updated_files.append(f)
                elif f.get("name", "").endswith(".py") and "test_" in f.get("name", ""):
                    # Use the already-patched content from fw_files
                    patched = next((x for x in fw_files if x.get("name") == py_name), None)
                    updated_files.append({**f, "name": py_name, "content": patched["content"] if patched else f.get("content", "")})
                elif f.get("name", "").endswith((".yaml", ".yml")):
                    updated_files.append({**f, "name": yaml_name})
                else:
                    updated_files.append(f)
            # Persist updated code (with new manifest + renamed files + patched py) to DB
            msg.code = _json2.dumps(updated_files, ensure_ascii=False)
            await db.commit()

        try:
            written = await _ssh_write_suite(folder, fw_files, dest_base=_FRAMEWORK_BASE)
        except Exception as e:
            raise HTTPException(500, f"SSH write failed: {e}")
        return_folder = f"test_framework/{target_module}"
        script = Script(
            name=f"Suite: {return_folder}",
            content=msg.code,
            script_type="python",
            file_path=return_folder,
            created_by=current_user.id,
        )
        db.add(script)
        await db.commit()
        await db.refresh(script)
        resp = {
            "ok": True,
            "folder": return_folder,
            "path": f"{_FRAMEWORK_BASE}",
            "files": written,
            "script_id": script.id,
        }
        if test_file_path:
            resp["test_file"] = test_file_path
        return resp

    # Legacy mode: write into automation/conv_<id>/
    # Auto-inject conftest.py if not already in files
    has_conftest = any(f.get("name") == "conftest.py" for f in files)
    if not has_conftest:
        conftest_content = '''\
import pytest
import os
import sys
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

automation_base = os.environ.get("AUTOMATION_BASE_PATH", "/home/test/sonicauto/automation")
_libs_path = os.path.join(automation_base, "_libs")
if _libs_path not in sys.path:
    sys.path.insert(0, _libs_path)

from _sonicwall_lib.sonicwall_client import get_client, commit, force_config_mode, rollback  # noqa


def pytest_configure(config):
    for m in ("zones", "os_type", "framework", "outputs", "dependencies",
              "requires", "products", "models", "smoke", "interface", "acl"):
        config.addinivalue_line("markers", f"{m}: sonicautox marker")


@pytest.fixture(scope="session")
def fw():
    """SonicOS 7 session — POST /auth with override=True enters config mode."""
    host = os.environ.get("TESTBED_FIREWALL_IP", "192.168.168.168")
    user = os.environ.get("TESTBED_FIREWALL_USER", "admin")
    pwd = os.environ.get("TESTBED_FIREWALL_PASSWORD", "password2")
    session = get_client(host, user, pwd)
    yield session
    try:
        session.delete(f"https://{host}/api/sonicos/auth", timeout=10)
    except Exception:
        pass
'''
        files = [{"name": "conftest.py", "language": "python", "content": conftest_content}] + files

    try:
        written = await _ssh_write_suite(folder, files)
    except Exception as e:
        raise HTTPException(500, f"SSH write failed: {e}")

    # Save Script record with folder path
    script = Script(
        name=f"Suite: {folder}",
        content=msg.code,
        script_type=(files[0].get("language", "python") if files else "python"),
        file_path=folder,
        created_by=current_user.id,
    )
    db.add(script)
    await db.commit()
    await db.refresh(script)

    return {
        "ok": True,
        "folder": folder,
        "path": f"{_AUTOMATION_BASE}/{folder}",
        "files": written,
        "script_id": script.id,
    }


@router.post("/automation/messages/{msg_id}/run-ssh", response_model=ExecutionRead)
async def run_message_ssh(
    msg_id: int,
    body: RunSSHRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    msg = await db.get(Message, msg_id)
    if not msg:
        raise HTTPException(404, "Message not found")

    output_folder = body.output_folder or f"conv_{msg.conversation_id}"

    # Read env_vars from testbed
    from app.models.testbed import Testbed
    env_vars: dict = {}
    if body.testbed_id:
        testbed = await db.get(Testbed, body.testbed_id)
        if testbed and testbed.env_vars:
            env_vars = testbed.env_vars if isinstance(testbed.env_vars, dict) else {}

    execution = Execution(
        message_id=msg_id,
        conversation_id=msg.conversation_id,
        testbed_id=body.testbed_id,
        status="running",
        triggered_by=current_user.id,
    )
    db.add(execution)
    await db.commit()
    await db.refresh(execution)

    manifest = _parse_manifest(msg.code)
    fw_mode = bool(manifest and manifest.get("framework"))
    test_file = (manifest or {}).get("test_file", "")

    background_tasks.add_task(
        _run_suite_via_ssh,
        execution_id=execution.id,
        output_folder=output_folder,
        env_vars=env_vars,
        pytest_args=body.pytest_args or "",
        framework_mode=fw_mode,
        test_file=test_file,
    )
    return execution


@router.post("/automation/debug/run-ssh", response_model=ExecutionRead)
async def debug_run_ssh(
    body: dict,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Run a test_framework test file directly via SSH — no message_id required."""
    test_file = (body or {}).get("test_file", "").strip()
    testbed_id = (body or {}).get("testbed_id")
    pytest_args = (body or {}).get("pytest_args", "")
    if not test_file:
        raise HTTPException(400, "test_file is required")

    env_vars: dict = {}
    if testbed_id:
        from app.models.testbed import Testbed
        testbed = await db.get(Testbed, int(testbed_id))
        if testbed and testbed.env_vars:
            env_vars = testbed.env_vars if isinstance(testbed.env_vars, dict) else {}

    execution = Execution(
        testbed_id=int(testbed_id) if testbed_id else None,
        status="running",
        triggered_by=current_user.id,
    )
    db.add(execution)
    await db.commit()
    await db.refresh(execution)

    background_tasks.add_task(
        _run_suite_via_ssh,
        execution_id=execution.id,
        output_folder="",
        env_vars=env_vars,
        pytest_args=pytest_args,
        framework_mode=True,
        test_file=test_file,
    )
    return execution


@router.get("/automation/debug/test-cases")
async def list_debug_test_cases(
    current_user: User = Depends(get_current_user),
):
    """List all test_*.py files under test_framework/tests/ on the worker host."""
    import asyncssh
    fw_base = _FRAMEWORK_BASE
    try:
        async with asyncssh.connect(
            _WORKER_HOST, username=_WORKER_SSH_USER, password=_WORKER_SSH_PASS,
            known_hosts=None, connect_timeout=10,
        ) as conn:
            result = await conn.run(
                f"find {fw_base}/tests -name 'test_*.py' | sort 2>/dev/null"
            )
            paths = [p.strip() for p in result.stdout.splitlines() if p.strip()]
    except Exception as e:
        raise HTTPException(500, f"SSH error: {e}")
    return {"test_cases": paths, "framework_base": fw_base}


@router.post("/automation/debug/troubleshoot")
async def debug_troubleshoot(
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """AI-powered failure analysis. mode='fix' (default): minimal patches. mode='refactor': full rewrite."""
    import asyncssh, json as _json, re as _re, difflib as _difflib
    from app.models.testbed import Testbed

    execution_id = (body or {}).get("execution_id")
    test_file_abs = (body or {}).get("test_file", "").strip()
    testbed_id = (body or {}).get("testbed_id")
    mode = (body or {}).get("mode", "fix")  # "fix" | "refactor"
    if not execution_id:
        raise HTTPException(400, "execution_id is required")

    ex = await db.get(Execution, int(execution_id))
    if not ex:
        raise HTTPException(404, "Execution not found")

    log_output = (ex.output or "")[:8000]

    _m = _re.search(r"test_framework/(.+)", test_file_abs)
    test_file_rel = _m.group(1) if _m else test_file_abs

    # ── Resolve firewall credentials from testbed's firewall node ─────────────
    fw_host = None
    fw_user = None
    fw_pass = None
    fw_port = 443
    if testbed_id:
        try:
            tb = await db.get(Testbed, int(testbed_id))
            if tb:
                for node in (tb.nodes or []):
                    if node.node_type == "firewall":
                        fw_host = node.ip_address
                        fw_user = node.ssh_username or node.username
                        fw_pass = node.ssh_password or node.password
                        break
                if not fw_host and tb.env_vars:
                    fw_host = tb.env_vars.get("TESTBED_FIREWALL_IP") or tb.env_vars.get("FIREWALL_HOST")
                    fw_user = tb.env_vars.get("TESTBED_FIREWALL_USER") or tb.env_vars.get("FIREWALL_USERNAME")
                    fw_pass = tb.env_vars.get("TESTBED_FIREWALL_PASSWORD") or tb.env_vars.get("FIREWALL_PASSWORD")
        except Exception:
            pass

    # ── Step 1: SSH probe ─────────────────────────────────────────────────────
    test_source = ""
    firewall_state = ""
    try:
        async with asyncssh.connect(
            _WORKER_HOST, username=_WORKER_SSH_USER, password=_WORKER_SSH_PASS,
            known_hosts=None, connect_timeout=10,
        ) as conn:
            r_src = await conn.run(
                f"docker exec {_WORKER_CONTAINER} cat {_FRAMEWORK_BASE}/{test_file_rel} 2>/dev/null"
            )
            test_source = r_src.stdout.strip()

            if fw_host and fw_user and fw_pass:
                probe_fw_init = f"api = SonicOSAPI('{fw_host}', '{fw_user}', '{fw_pass}', {fw_port})"
                probe_comment = f"# firewall: {fw_host} (from testbed node)"
            else:
                probe_fw_init = (
                    "from src.core.utils.config import Config\n"
                    "c = Config()\n"
                    "api = SonicOSAPI(c.FIREWALL_HOST, c.FIREWALL_USERNAME, c.FIREWALL_PASSWORD, c.FIREWALL_API_PORT)"
                )
                probe_comment = "# firewall: from .env"

            probe_script = f"""\
import sys, warnings, os
warnings.filterwarnings('ignore')
os.chdir('{_FRAMEWORK_BASE}')
sys.path.insert(0, '{_FRAMEWORK_BASE}/src')
import logging
logging.disable(logging.CRITICAL)
from dotenv import load_dotenv
load_dotenv('{_FRAMEWORK_BASE}/.env')
from src.firewall.sonicos_api import SonicOSAPI
{probe_comment}
{probe_fw_init}
api.login()
r = api._request('GET', '/sonicos/interfaces/ipv4')
print(r.text[:4000])
"""
            probe_path_on_host = "/tmp/_fw_probe.py"
            probe_path_in_container = f"{_FRAMEWORK_BASE}/_fw_probe.py"
            await conn.run(f"cat > {probe_path_on_host} << 'PROBE_EOF'\n{probe_script}\nPROBE_EOF")
            await conn.run(f"docker cp {probe_path_on_host} {_WORKER_CONTAINER}:{probe_path_in_container}")
            r_fw = await conn.run(
                f"docker exec {_WORKER_CONTAINER} python3 {probe_path_in_container} 2>/dev/null",
                timeout=30,
            )
            firewall_state = r_fw.stdout.strip()
            if not firewall_state:
                r_fw2 = await conn.run(
                    f"docker exec {_WORKER_CONTAINER} python3 {probe_path_in_container} 2>&1",
                    timeout=30,
                )
                firewall_state = r_fw2.stdout.strip() or "(probe produced no output)"
            await conn.run(f"docker exec {_WORKER_CONTAINER} rm -f {probe_path_in_container}")
    except Exception as _probe_err:
        firewall_state = f"(防火墙探测失败: {_probe_err})"

    # ── Step 2: Pre-parse pytest log (deterministic, no AI) ──────────────────
    failed_tests = _re.findall(r"FAILED\s+(\S+::\S+)", log_output)
    assertion_pairs = _re.findall(
        r"AssertionError: assert (.+?) ==[ \t]*(.+?)(?:\r?\n|$)", log_output
    )
    failing_func = failed_tests[0].split("::")[-1] if failed_tests else None

    def _extract_method(source: str, func_name: str) -> str:
        """Return the named method body (±5 lines context). Fallback: full source."""
        if not func_name or not source:
            return source or ""
        lines = source.splitlines()
        start = next(
            (i for i, l in enumerate(lines) if _re.search(rf"def {func_name}\b", l)), None
        )
        if start is None:
            return source
        indent = len(lines[start]) - len(lines[start].lstrip())
        end = len(lines)
        for i in range(start + 1, len(lines)):
            stripped = lines[i].lstrip()
            if stripped.startswith("def ") and (len(lines[i]) - len(stripped)) <= indent:
                end = i
                break
        return "\n".join(lines[max(0, start - 5):end])

    def _apply_patches(source: str, patches: list) -> tuple:
        """Apply [{old, new}] patches. Returns (patched_source, [skipped_old_lines]).

        Matching strategy (in order):
        1. Exact match (trailing-whitespace-normalised)
        2. Indent-agnostic: compare stripped content; if matched, graft the new
           content onto the original line's indentation (handles AI indent drift).
        """
        lines = source.splitlines(keepends=True)
        skipped = []
        for p in patches:
            old = p.get("old", "")
            new = p.get("new", "")
            old_norm = old.rstrip()
            old_stripped = old.strip()
            new_stripped = new.strip()
            found = False
            # Pass 1: exact (trailing-whitespace-normalised)
            for i, ln in enumerate(lines):
                if ln.rstrip("\n\r ") == old_norm:
                    lines[i] = new + "\n"
                    found = True
                    break
            # Pass 2: indent-agnostic — same content, different indent
            if not found and old_stripped:
                for i, ln in enumerate(lines):
                    actual = ln.rstrip("\n\r")
                    if actual.strip() == old_stripped:
                        # Preserve original indentation, graft new content
                        orig_indent = len(actual) - len(actual.lstrip())
                        lines[i] = actual[:orig_indent] + new_stripped + "\n"
                        found = True
                        break
            if not found:
                skipped.append(old)
        return "".join(lines), skipped

    def _build_changes(old_src: str, new_src: str, rel_path: str) -> list:
        """Build structured diff hunks for frontend rendering."""
        abs_path = f"{_FRAMEWORK_BASE}/{rel_path}"
        old_lines = old_src.splitlines(keepends=True)
        new_lines = new_src.splitlines(keepends=True)
        hunks = []
        for group in _difflib.SequenceMatcher(None, old_lines, new_lines).get_grouped_opcodes(3):
            hunk_lines = []
            start_new = group[0][3] + 1
            for tag, i1, i2, j1, j2 in group:
                if tag == "equal":
                    for ln in new_lines[j1:j2]:
                        hunk_lines.append({"op": " ", "text": ln.rstrip("\n")})
                elif tag in ("replace", "delete"):
                    for ln in old_lines[i1:i2]:
                        hunk_lines.append({"op": "-", "text": ln.rstrip("\n")})
                    if tag == "replace":
                        for ln in new_lines[j1:j2]:
                            hunk_lines.append({"op": "+", "text": ln.rstrip("\n")})
                elif tag == "insert":
                    for ln in new_lines[j1:j2]:
                        hunk_lines.append({"op": "+", "text": ln.rstrip("\n")})
            if any(l["op"] != " " for l in hunk_lines):
                hunks.append({"start_line": start_new, "lines": hunk_lines})
        return [{"file": rel_path, "abs_path": abs_path, "hunks": hunks}] if hunks else []

    # ── Step 3: AI analysis — two modes ──────────────────────────────────────
    if mode == "refactor":
        # ── Mode B: full refactor ─────────────────────────────────────────────
        system_prompt_refactor = """\
You are performing a REFACTORING task on a SonicWall test automation file — improving code quality, NOT fixing a bug.

You are explicitly ALLOWED to:
- Rename variables and methods for clarity
- Extract helper functions and reduce duplication
- Add type hints, docstrings, and comments
- Reorganize imports and class structure
- Add new utility methods if they simplify the logic
- Improve error handling and logging

RULES:
- After ANY PUT/POST/DELETE to SonicOS API, the code MUST call sonicos_api.post_pending_config()
- Return the COMPLETE refactored Python file as fixed_code (no truncation)
- Explain each structural change in fix_description (Chinese)

Return ONLY this JSON (no markdown fences):
{
  "root_cause": "重构目的（中文）",
  "debug_steps": [],
  "firewall_finding": "",
  "fix_needed": true,
  "fix_description": "说明每处结构性改动及原因（中文）",
  "fixed_code": "# complete refactored Python file"
}
"""
        user_msg = (
            f"## 完整测试文件源码 ({test_file_rel})\n```python\n{test_source or '(empty)'}\n```\n\n"
            f"## 防火墙当前接口状态\n```json\n{firewall_state or '(unavailable)'}\n```"
        )
        ai_result = await ai_client.chat(
            [{"role": "user", "content": user_msg}],
            system_prompt=system_prompt_refactor,
            max_tokens=4096,
            temperature=0.3,
        )
        raw = ai_result["content"].strip()
        raw_json = _re.sub(r"^```[a-z]*\n?", "", raw)
        raw_json = _re.sub(r"\n?```$", "", raw_json).strip()
        try:
            analysis = _json.loads(raw_json)
            analysis.setdefault("root_cause", "重构优化")
            analysis.setdefault("debug_steps", [])
            analysis.setdefault("firewall_finding", "")
            analysis.setdefault("fix_needed", True)
            analysis.setdefault("fix_description", "")
            analysis.setdefault("fixed_code", None)
            analysis["fix_needed"] = True
            analysis["patch_warnings"] = []
        except Exception:
            analysis = {
                "root_cause": raw, "debug_steps": [], "firewall_finding": "",
                "fix_needed": False, "fix_description": "", "fixed_code": None, "patch_warnings": [],
            }
        changes = _build_changes(test_source or "", analysis.get("fixed_code") or "", test_file_rel)

    else:
        # ── Mode A: minimal fix (patches schema) ─────────────────────────────
        method_context = _extract_method(test_source, failing_func)
        assertion_hint = ""
        if assertion_pairs:
            pairs_str = "; ".join(f"actual={a}, expected={e}" for a, e in assertion_pairs[:3])
            assertion_hint = f"\n\nPre-parsed assertion failures: {pairs_str}"

        system_prompt_fix = """\
You are a senior SonicWall firewall test automation engineer performing a MINIMAL bug fix.

You will receive:
1. The pytest failure log
2. ONLY the failing method's source (not the whole file)
3. Live firewall state from SonicOS API

Your task: identify the MINIMUM set of line changes to fix the failure.

STRICT CONSTRAINTS — DO NOT violate:
- DO NOT rename variables, methods, or classes
- DO NOT add new helper methods or utility functions
- DO NOT reorganize imports or reorder code
- DO NOT add comments, docstrings, or type hints
- DO NOT refactor working code "while you're at it"
- If a line works correctly, leave it exactly as-is
- For assertion value mismatches: change ONLY the expected value to match the actual firewall state
- patches list must be minimum necessary — if 1 line fixes it, return exactly 1 patch
- fix_needed=false if no code change is required (purely a firewall config issue)

Return ONLY this JSON (no markdown fences):
{
  "root_cause": "一句话根本原因（中文）",
  "debug_steps": ["步骤1", "步骤2"],
  "firewall_finding": "防火墙实际状态与测试期望值的差异（中文）",
  "fix_needed": true|false,
  "fix_description": "说明改了哪行以及为什么（中文）",
  "patches": [
    {"old": "    assert iface[\\"ip_assignment\\"][\\"zone\\"] == \\"DMZ\\"",
     "new": "    assert iface[\\"ip_assignment\\"][\\"zone\\"] == \\"LAN\\""}
  ]
}

patches must be [] if fix_needed=false.
Each patch old/new must be the COMPLETE line including all leading whitespace (spaces/tabs).
"""
        user_msg = (
            f"## pytest 失败日志\n```\n{log_output}\n```"
            f"{assertion_hint}\n\n"
            f"## 失败方法源码 ({failing_func or test_file_rel})\n```python\n{method_context}\n```\n\n"
            f"## 防火墙当前接口状态（SonicOS API 实时查询）\n```json\n{firewall_state or '(unavailable)'}\n```"
        )
        ai_result = await ai_client.chat(
            [{"role": "user", "content": user_msg}],
            system_prompt=system_prompt_fix,
            max_tokens=2048,
            temperature=0,
        )
        raw = ai_result["content"].strip()
        raw_json = _re.sub(r"^```[a-z]*\n?", "", raw)
        raw_json = _re.sub(r"\n?```$", "", raw_json).strip()
        try:
            analysis = _json.loads(raw_json)
            analysis.setdefault("root_cause", raw)
            analysis.setdefault("debug_steps", [])
            analysis.setdefault("firewall_finding", "")
            analysis.setdefault("fix_needed", bool(analysis.get("patches")))
            analysis.setdefault("fix_description", "")
            analysis.setdefault("patches", [])
            if analysis.get("patches"):
                analysis["fix_needed"] = True
        except Exception:
            analysis = {
                "root_cause": raw, "debug_steps": [], "firewall_finding": "",
                "fix_needed": False, "fix_description": "", "patches": [],
            }

        # Apply patches to produce fixed_code
        patches = analysis.get("patches") or []
        patch_warnings = []
        if patches and test_source:
            fixed_code, patch_warnings = _apply_patches(test_source, patches)
            analysis["fixed_code"] = fixed_code
        else:
            analysis["fixed_code"] = None
        analysis["patch_warnings"] = patch_warnings

        changes = _build_changes(test_source or "", analysis.get("fixed_code") or "", test_file_rel)

    return {
        "execution_id": execution_id,
        "test_file": test_file_rel,
        "mode": mode,
        "analysis": analysis,
        "changes": changes,
        "model": ai_result.get("model", ""),
    }


@router.post("/automation/debug/apply-fix")
async def debug_apply_fix(
    body: dict,
    current_user: User = Depends(get_current_user),
):
    """Write AI-suggested fixed code to the Worker's test_framework, verify it, report restart status."""
    import asyncssh as _asyncssh

    test_file = (body or {}).get("test_file", "").strip()   # e.g. tests/api/test_xxx.py
    fixed_code = (body or {}).get("fixed_code", "").strip()
    if not test_file or not fixed_code:
        raise HTTPException(400, "test_file and fixed_code are required")

    remote_path = f"{_FRAMEWORK_BASE}/{test_file}"

    # Write via SFTP
    try:
        await _ssh_write_suite(
            folder="",
            files=[{"name": test_file, "language": "python", "content": fixed_code}],
            dest_base=_FRAMEWORK_BASE,
        )
    except Exception as e:
        raise HTTPException(500, f"SSH write failed: {e}")

    # Verify: read back first few lines and check Python syntax
    verify_ok = False
    syntax_ok = False
    restart_needed = False
    restart_done = False
    restart_error = None
    verify_preview = ""

    try:
        async with _asyncssh.connect(
            _WORKER_HOST, username=_WORKER_SSH_USER, password=_WORKER_SSH_PASS,
            known_hosts=None, connect_timeout=10,
        ) as conn:
            # Read back to confirm write
            r_verify = await conn.run(f"cat {remote_path} 2>/dev/null | head -10")
            verify_preview = r_verify.stdout.strip()
            verify_ok = bool(verify_preview) and verify_preview != "null"

            # Check Python syntax inside container
            r_syntax = await conn.run(
                f"docker exec {_WORKER_CONTAINER} python3 -m py_compile "
                f"{remote_path} 2>&1 && echo SYNTAX_OK"
            )
            syntax_ok = "SYNTAX_OK" in r_syntax.stdout

            # Pytest test files don't require container restart — changes are picked up
            # on next pytest invocation. However if conftest.py or src/ files changed,
            # __pycache__ should be cleared.
            is_conftest = "conftest" in test_file or test_file.startswith("src/")
            if is_conftest:
                restart_needed = True
                r_clear = await conn.run(
                    f"docker exec {_WORKER_CONTAINER} bash -c "
                    f"'find {_FRAMEWORK_BASE} -name __pycache__ -type d | xargs rm -rf' 2>&1"
                )
                restart_done = r_clear.exit_status == 0
            else:
                # For regular test files, just clear pycache for this file's dir
                test_dir = remote_path.rsplit("/", 1)[0]
                await conn.run(
                    f"docker exec {_WORKER_CONTAINER} bash -c "
                    f"'rm -rf {test_dir}/__pycache__' 2>&1"
                )
                restart_needed = False
                restart_done = False

    except Exception as e:
        restart_error = str(e)

    return {
        "ok": True,
        "path": remote_path,
        "preview": verify_preview or "\n".join(fixed_code.splitlines()[:8]),
        "verify_ok": verify_ok,
        "syntax_ok": syntax_ok,
        "restart_needed": restart_needed,
        "restart_done": restart_done,
        "restart_error": restart_error,
    }


def _sse_auto(obj: dict) -> str:
    import json as _json
    return f"data: {_json.dumps(obj, ensure_ascii=False)}\n\n"


@router.get("/automation/debug/auto-debug/stream")
async def auto_debug_stream(
    test_file: str = Query(...),
    testbed_id: Optional[int] = Query(None),
    token: str = Query(...),
    max_attempts: int = Query(3),
    token_budget: int = Query(60000),
    max_ai_calls: int = Query(15),
    db: AsyncSession = Depends(get_db),
):
    """
    全自动调试 SSE stream.
    修复目标是 ai_cases.yaml 中的 case dict，而非 Python 测试文件。
    Phase 1: full pytest → collect failed case IDs (parametrize ids only).
    Phase 2: per-case → read YAML → AI returns corrected case dict → write YAML → re-run.
    Phase 3: final full run + debug_log writeback.
    """
    import asyncssh as _asyncssh, re as _re, json as _json, yaml as _yaml
    from app.core.security import decode_token as _decode_token
    from app.core.token_blocklist import is_revoked as _is_revoked
    from app.models.testbed import Testbed

    # ── Auth ────────────────────────────────────────────────────────────────
    payload = _decode_token(token)
    if not payload:
        async def _auth_err():
            yield _sse_auto({"level": "ERROR", "msg": "Invalid token"})
            yield _sse_auto({"level": "DONE"})
        return StreamingResponse(_auth_err(), media_type="text/event-stream",
                                 headers={"X-Accel-Buffering": "no"})
    jti = payload.get("jti")
    if jti and await _is_revoked(jti):
        async def _revoked():
            yield _sse_auto({"level": "ERROR", "msg": "Token revoked"})
            yield _sse_auto({"level": "DONE"})
        return StreamingResponse(_revoked(), media_type="text/event-stream",
                                 headers={"X-Accel-Buffering": "no"})

    # ── Resolve firewall credentials ─────────────────────────────────────
    fw_host, fw_user, fw_pass, fw_port = None, None, None, 443
    if testbed_id:
        try:
            tb = await db.get(Testbed, testbed_id)
            if tb:
                for node in (tb.nodes or []):
                    if node.node_type == "firewall":
                        fw_host = node.ip_address
                        fw_user = node.ssh_username or node.username
                        fw_pass = node.ssh_password or node.password
                        break
                if not fw_host and tb.env_vars:
                    fw_host = tb.env_vars.get("TESTBED_FIREWALL_IP") or tb.env_vars.get("FIREWALL_HOST")
                    fw_user = tb.env_vars.get("TESTBED_FIREWALL_USER") or tb.env_vars.get("FIREWALL_USERNAME")
                    fw_pass = tb.env_vars.get("TESTBED_FIREWALL_PASSWORD") or tb.env_vars.get("FIREWALL_PASSWORD")
        except Exception:
            pass

    # ── Derive paths ──────────────────────────────────────────────────────
    _m = _re.search(r"test_framework/(.+)", test_file)
    test_file_rel = _m.group(1) if _m else test_file

    # tests/api/zones/test_zones_ai.py → tests/api/data/zones/ai_cases.yaml
    _module_m = _re.search(r"tests/api/(?:[^/]+/)*test_(\w+?)(?:_ai)?\.py$", test_file_rel)
    _module_name = _module_m.group(1) if _module_m else None
    remote_yaml_path = (
        f"{_FRAMEWORK_BASE}/tests/api/data/{_module_name}/ai_cases.yaml"
        if _module_name else None
    )

    async def _stream():
        nonlocal fw_host, fw_user, fw_pass, fw_port

        token_used = 0
        ai_calls = 0
        case_status: dict[str, str] = {}
        case_debug_notes: dict[str, dict] = {}

        # ── SSH helpers ──────────────────────────────────────────────────
        async def _run_pytest(k_filter: str = "") -> tuple[str, int]:
            k_flag = f"-k {_shlex.quote(k_filter)}" if k_filter else ""
            cmd = (
                f"docker exec {_WORKER_CONTAINER} "
                f"bash -c 'cd {_FRAMEWORK_BASE} && "
                f"python3 -m pytest {_shlex.quote(test_file_rel)} -v --tb=short {k_flag} 2>&1'"
            )
            try:
                async with _asyncssh.connect(
                    _WORKER_HOST, username=_WORKER_SSH_USER, password=_WORKER_SSH_PASS,
                    known_hosts=None, connect_timeout=10,
                ) as conn:
                    r = await conn.run(cmd, timeout=180)
                    return r.stdout, r.exit_status or 0
            except Exception as e:
                return f"SSH error: {e}", 1

        def _parse_parametrize_ids(marker: str, output: str) -> list[str]:
            """Extract pytest parametrize IDs from PASSED/FAILED lines.
            Only matches IDs inside [...], never class/function names."""
            ids = []
            for m in _re.finditer(rf"{marker}\s+\S+\[([^\]]+)\]", output):
                cid = m.group(1)
                if cid not in ids:
                    ids.append(cid)
            return ids

        async def _probe_firewall() -> str:
            try:
                if fw_host and fw_user and fw_pass:
                    probe_fw_init = f"api = SonicOSAPI('{fw_host}', '{fw_user}', '{fw_pass}', {fw_port})"
                    probe_comment = f"# firewall: {fw_host}"
                else:
                    probe_fw_init = (
                        "from src.core.utils.config import Config\n"
                        "c = Config()\n"
                        "api = SonicOSAPI(c.FIREWALL_HOST, c.FIREWALL_USERNAME,"
                        " c.FIREWALL_PASSWORD, c.FIREWALL_API_PORT)"
                    )
                    probe_comment = "# firewall: from .env"
                probe_script = f"""\
import sys, warnings, os
warnings.filterwarnings('ignore')
os.chdir('{_FRAMEWORK_BASE}')
sys.path.insert(0, '{_FRAMEWORK_BASE}/src')
import logging; logging.disable(logging.CRITICAL)
from dotenv import load_dotenv
load_dotenv('{_FRAMEWORK_BASE}/.env')
from src.firewall.sonicos_api import SonicOSAPI
{probe_comment}
{probe_fw_init}
api.login()
import json
# probe zones + interfaces for context
zones = api._request('GET', '/sonicos/zones')
ifaces = api._request('GET', '/sonicos/interfaces/ipv4')
print(json.dumps({{"zones": zones.json(), "ifaces_status": ifaces.status_code}}, ensure_ascii=False)[:4000])
"""
                async with _asyncssh.connect(
                    _WORKER_HOST, username=_WORKER_SSH_USER, password=_WORKER_SSH_PASS,
                    known_hosts=None, connect_timeout=10,
                ) as conn:
                    probe_host = "/tmp/_fw_probe_ad.py"
                    probe_cont = f"{_FRAMEWORK_BASE}/_fw_probe_ad.py"
                    await conn.run(f"cat > {probe_host} << 'PROBE_EOF'\n{probe_script}\nPROBE_EOF")
                    await conn.run(f"docker cp {probe_host} {_WORKER_CONTAINER}:{probe_cont}")
                    r_fw = await conn.run(
                        f"docker exec {_WORKER_CONTAINER} python3 {probe_cont} 2>/dev/null", timeout=30
                    )
                    fw_state = r_fw.stdout.strip() or "(no output)"
                    await conn.run(f"docker exec {_WORKER_CONTAINER} rm -f {probe_cont}")
                    return fw_state
            except Exception as e:
                return f"(probe failed: {e})"

        async def _load_remote_yaml() -> dict:
            """Read ai_cases.yaml from worker container. Returns case dict."""
            if not remote_yaml_path:
                return {}
            try:
                async with _asyncssh.connect(
                    _WORKER_HOST, username=_WORKER_SSH_USER, password=_WORKER_SSH_PASS,
                    known_hosts=None, connect_timeout=10,
                ) as conn:
                    r = await conn.run(
                        f"docker exec {_WORKER_CONTAINER} cat {remote_yaml_path} 2>/dev/null"
                    )
                    return _yaml.safe_load(r.stdout) or {}
            except Exception:
                return {}

        async def _save_remote_yaml(cases: dict) -> bool:
            """Write cases dict back to ai_cases.yaml on worker container."""
            if not remote_yaml_path:
                return False
            try:
                new_yaml = _yaml.dump(
                    cases, allow_unicode=True, default_flow_style=False, sort_keys=False
                )
                async with _asyncssh.connect(
                    _WORKER_HOST, username=_WORKER_SSH_USER, password=_WORKER_SSH_PASS,
                    known_hosts=None, connect_timeout=10,
                ) as conn:
                    async with conn.start_sftp_client() as sftp:
                        async with await sftp.open(remote_yaml_path, "w") as fp:
                            await fp.write(new_yaml)
                return True
            except Exception:
                return False

        def _extract_error_block(output: str, case_id: str) -> str:
            """Extract the failure traceback block for a specific case_id."""
            lines = output.splitlines()
            # Find the section header line like: "_ _ _ test_case[zones_get_list] _ _"
            # or the FAILED short-test-summary line
            start = None
            for i, line in enumerate(lines):
                if f"[{case_id}]" in line and (
                    line.lstrip().startswith("_") or "FAILED" in line or "ERROR" in line
                ):
                    start = i
                    break
            if start is None:
                # fallback: all lines mentioning case_id
                return "\n".join(l for l in lines if case_id in l)[:2000]
            block = []
            for line in lines[start:start + 100]:
                block.append(line)
                # stop at next section separator (===... or ---...)
                if len(block) > 4 and len(line) > 40 and _re.match(r"[=\-]{10,}", line):
                    break
            return "\n".join(block)

        # ── Firewall query helper (SSH → docker exec python probe) ──────
        async def _fw_query(endpoints: list[str]) -> dict[str, str]:
            """Execute multiple SonicOS API GET calls via SSH proxy.
            Returns {endpoint: response_text}."""
            results: dict[str, str] = {}
            if not endpoints:
                return results
            if fw_host and fw_user and fw_pass:
                probe_fw_init = f"api = SonicOSAPI('{fw_host}', '{fw_user}', '{fw_pass}', {fw_port})"
            else:
                probe_fw_init = (
                    "from src.core.utils.config import Config\n"
                    "c = Config()\n"
                    "api = SonicOSAPI(c.FIREWALL_HOST, c.FIREWALL_USERNAME,"
                    " c.FIREWALL_PASSWORD, c.FIREWALL_API_PORT)"
                )
            ep_list_py = _json.dumps(endpoints)
            probe_script = f"""\
import sys, warnings, os, json
warnings.filterwarnings('ignore')
os.chdir('{_FRAMEWORK_BASE}')
sys.path.insert(0, '{_FRAMEWORK_BASE}/src')
import logging; logging.disable(logging.CRITICAL)
from dotenv import load_dotenv
load_dotenv('{_FRAMEWORK_BASE}/.env')
from src.firewall.sonicos_api import SonicOSAPI
{probe_fw_init}
api.login()
endpoints = {ep_list_py}
out = {{}}
for ep in endpoints:
    try:
        r = api._request('GET', ep)
        out[ep] = r.text[:2000]
    except Exception as e:
        out[ep] = f'error: {{e}}'
print(json.dumps(out, ensure_ascii=False))
"""
            try:
                async with _asyncssh.connect(
                    _WORKER_HOST, username=_WORKER_SSH_USER, password=_WORKER_SSH_PASS,
                    known_hosts=None, connect_timeout=10,
                ) as conn:
                    probe_host = "/tmp/_fw_query_ad.py"
                    probe_cont = f"{_FRAMEWORK_BASE}/_fw_query_ad.py"
                    await conn.run(f"cat > {probe_host} << 'PROBE_EOF'\n{probe_script}\nPROBE_EOF")
                    await conn.run(f"docker cp {probe_host} {_WORKER_CONTAINER}:{probe_cont}")
                    r_fw = await conn.run(
                        f"docker exec {_WORKER_CONTAINER} python3 {probe_cont} 2>/dev/null", timeout=30
                    )
                    await conn.run(f"docker exec {_WORKER_CONTAINER} rm -f {probe_cont}")
                    raw_out = r_fw.stdout.strip()
                    if raw_out:
                        results = _json.loads(raw_out)
            except Exception as e:
                results = {"_error": str(e)}
            return results

        # ── AI Round 1: decide which FW endpoints to query ───────────────
        async def _ai_plan_query(
            case_id: str, case_dict: dict, error_log: str, fw_state_summary: str,
        ) -> list[str]:
            """Ask AI what firewall endpoints it needs to query to diagnose the failure.
            Returns list of SonicOS API paths like ['/sonicos/zones', '/sonicos/interfaces/ipv4']."""
            nonlocal token_used, ai_calls
            case_yaml_str = _yaml.dump(
                {case_id: case_dict}, allow_unicode=True, default_flow_style=False
            )
            plan_prompt = """\
You are diagnosing a SonicWall pytest failure. Before fixing, you need real firewall data.
Based on the failing case and error, list the SonicOS REST API paths you need to GET.

Rules:
- Use paths starting with /sonicos/ (NOT /api/sonicos/)
- Only GET requests
- Include only paths relevant to the failure
- Maximum 4 paths

Return ONLY a JSON array of strings, e.g.:
["/sonicos/zones", "/sonicos/address-objects/ipv4"]
"""
            user_msg = (
                f"## 失败日志\n```\n{error_log[:2000]}\n```\n\n"
                f"## YAML case\n```yaml\n{case_yaml_str}\n```\n\n"
                f"## 已知防火墙状态摘要\n{fw_state_summary[:500]}"
            )
            ai_result = await ai_client.chat(
                [{"role": "user", "content": user_msg}],
                system_prompt=plan_prompt,
                max_tokens=256,
                temperature=0,
            )
            ai_calls += 1
            usage = ai_result.get("usage", {})
            token_used += usage.get("total_tokens", 0) or (
                usage.get("input_tokens", 0) + usage.get("output_tokens", 0)
            )
            raw = ai_result["content"].strip()
            raw = _re.sub(r"^```[a-z]*\n?", "", raw)
            raw = _re.sub(r"\n?```$", "", raw).strip()
            try:
                paths = _json.loads(raw)
                if isinstance(paths, list):
                    return [str(p) for p in paths if isinstance(p, str)][:4]
            except Exception:
                pass
            # fallback: extract anything that looks like /sonicos/...
            return _re.findall(r"/sonicos/[^\s\"',]+", raw)[:4]

        # ── AI Round 2: fix case dict with full firewall context ─────────
        async def _ai_fix_yaml_case(
            case_id: str,
            case_dict: dict,
            error_log: str,
            fw_data: dict[str, str],
            attempt: int,
        ) -> dict:
            """Ask AI to return a corrected YAML case dict with full firewall context."""
            nonlocal token_used, ai_calls

            case_yaml_str = _yaml.dump(
                {case_id: case_dict}, allow_unicode=True, default_flow_style=False
            )
            fw_data_str = _json.dumps(fw_data, ensure_ascii=False, indent=2)[:4000]

            system_prompt = """\
You are a SonicWall test automation engineer. The test framework is YAML-driven:
each test case in ai_cases.yaml maps directly to one HTTP call on the SonicOS firewall.

Key YAML case fields:
  id, method, endpoint, payload, expected_status, expected_fields, setup, teardown

SonicOS API rules (MUST follow):
1. POST/PUT/PATCH payloads must wrap resource in an array:
   {"zones": [{"name":"x","security_type":"trusted"}]}  ← correct
2. Missing resources return HTTP 400 (E_NO_MATCH), NOT 404.
3. Endpoints: /api/sonicos/zones (collection), /api/sonicos/zones/name/LAN (by-name)
   Use REAL resource names/UUIDs from the firewall data provided.
4. setup required before DELETE/PUT/PATCH by-name (POST-create first).
5. reporting/* returns bare list — no expected_fields.status.
6. teardown.endpoint → /sonicos/... (no /api); case/setup.endpoint → /api/sonicos/...
7. GET by-name response: {"zones":[{...}]} — use "zones[0].name": "LAN" in expected_fields.

You have been given LIVE firewall API responses — use the actual resource names and UUIDs from them.

Return ONLY this JSON (no markdown fences):
{
  "root_cause": "一句话根本原因（中文）",
  "fix_description": "说明修改了哪些字段及原因，引用防火墙数据中的真实值（中文）",
  "fix_needed": true|false,
  "fixed_case": { /* complete corrected case dict — ALL fields */ }
}
fixed_case must be null if fix_needed=false.
"""
            user_msg = (
                f"## pytest 失败日志（case: {case_id}，第 {attempt} 次尝试）\n"
                f"```\n{error_log[:3000]}\n```\n\n"
                f"## 当前 YAML case\n```yaml\n{case_yaml_str}\n```\n\n"
                f"## 防火墙实时 API 查询结果\n```json\n{fw_data_str}\n```"
            )
            ai_result = await ai_client.chat(
                [{"role": "user", "content": user_msg}],
                system_prompt=system_prompt,
                max_tokens=2048,
                temperature=0,
            )
            ai_calls += 1
            usage = ai_result.get("usage", {})
            token_used += usage.get("total_tokens", 0) or (
                usage.get("input_tokens", 0) + usage.get("output_tokens", 0)
            )

            raw = ai_result["content"].strip()
            raw_json = _re.sub(r"^```[a-z]*\n?", "", raw)
            raw_json = _re.sub(r"\n?```$", "", raw_json).strip()
            try:
                analysis = _json.loads(raw_json)
            except Exception:
                analysis = {
                    "root_cause": raw[:300], "fix_description": "", "fix_needed": False, "fixed_case": None,
                }
            analysis.setdefault("root_cause", "")
            analysis.setdefault("fix_description", "")
            analysis.setdefault("fix_needed", analysis.get("fixed_case") is not None)
            analysis.setdefault("fixed_case", None)
            return analysis

        # ════════════════════════════════════════════════════════════════
        # Phase 1 — Initial full run
        # ════════════════════════════════════════════════════════════════
        yield _sse_auto({"level": "INFO", "msg": "[Phase 1] 执行完整 pytest..."})
        full_output, full_exit = await _run_pytest()
        failed_cases = _parse_parametrize_ids("FAILED", full_output)
        passed_cases = _parse_parametrize_ids("PASSED", full_output)

        for c in passed_cases:
            case_status[c] = "already_passed"

        if not failed_cases:
            yield _sse_auto({"level": "INFO", "msg": "[Phase 1] 全部通过，无需调试"})
            yield _sse_auto({
                "level": "DONE",
                "msg": "自动调试完成 — 全部通过",
                "result": {
                    "total": len(passed_cases),
                    "final_passed": len(passed_cases),
                    "final_failed": 0,
                    "cases": case_status,
                    "token_used": token_used,
                    "ai_calls": ai_calls,
                    "exit_reason": "all_passed",
                },
            })
            return

        yield _sse_auto({
            "level": "INFO",
            "msg": f"[Phase 1] 通过 {len(passed_cases)} 个，失败 {len(failed_cases)} 个 → 开始逐 case 调试",
        })

        # ════════════════════════════════════════════════════════════════
        # Phase 2 — Per-case debug loop (fix YAML, not Python)
        # ════════════════════════════════════════════════════════════════
        fw_state = await _probe_firewall()
        yield _sse_auto({"level": "INFO", "msg": f"[Phase 2] 防火墙基础探测完成，开始逐 case 调试（共 {len(failed_cases)} 个）"})

        if not remote_yaml_path:
            yield _sse_auto({"level": "WARN", "msg": "[Phase 2] 无法推断 ai_cases.yaml 路径，跳过 YAML 修复"})
        else:
            # Load YAML once upfront
            all_cases = await _load_remote_yaml()
            if not all_cases:
                yield _sse_auto({"level": "WARN", "msg": f"[Phase 2] 读取 {remote_yaml_path} 失败或为空"})

            for case_id in failed_cases:
                if token_used >= token_budget:
                    case_status[case_id] = "skipped_budget"
                    case_debug_notes[case_id] = {
                        "error": "token budget exhausted", "root_cause": "Token 预算耗尽",
                        "fix": "N/A", "status": "skipped_budget",
                    }
                    yield _sse_auto({"level": "WARN", "msg": f"[{case_id}] Token 预算耗尽，跳过"})
                    continue
                if ai_calls >= max_ai_calls:
                    case_status[case_id] = "skipped_budget"
                    case_debug_notes[case_id] = {
                        "error": "AI call limit reached", "root_cause": "AI 调用次数上限",
                        "fix": "N/A", "status": "skipped_budget",
                    }
                    yield _sse_auto({"level": "WARN", "msg": f"[{case_id}] AI 调用次数上限，跳过"})
                    continue

                if case_id not in all_cases:
                    yield _sse_auto({"level": "WARN", "msg": f"[{case_id}] 未在 ai_cases.yaml 中找到，跳过"})
                    case_status[case_id] = "skipped_attempts"
                    continue

                case_passed = False
                last_error = ""
                last_root_cause = ""
                last_fix = ""

                for attempt in range(1, max_attempts + 1):
                    yield _sse_auto({"level": "INFO", "msg": f"[{case_id}] 尝试 {attempt}/{max_attempts} — 运行..."})
                    case_out, case_exit = await _run_pytest(case_id)

                    # Determine pass: exit 0 AND no FAILED marker for this case
                    this_failed = _parse_parametrize_ids("FAILED", case_out)
                    if case_exit == 0 and case_id not in this_failed:
                        case_passed = True
                        case_status[case_id] = "fixed" if attempt > 1 else "already_passed"
                        yield _sse_auto({"level": "INFO", "msg": f"[{case_id}] ✓ 通过（尝试 {attempt} 次）"})
                        break

                    error_block = _extract_error_block(case_out, case_id)
                    last_error = error_block[:600]

                    if token_used >= token_budget or ai_calls >= max_ai_calls:
                        yield _sse_auto({"level": "WARN", "msg": f"[{case_id}] 预算耗尽，跳过剩余尝试"})
                        break

                    yield _sse_auto({"level": "INFO", "msg": f"[{case_id}] 仍然失败，AI 规划防火墙查询..."})
                    query_paths = await _ai_plan_query(
                        case_id, all_cases[case_id], error_block, fw_state
                    )
                    fw_data: dict[str, str] = {}
                    if query_paths:
                        yield _sse_auto({"level": "INFO", "msg": f"[{case_id}] 查询防火墙：{query_paths}"})
                        fw_data = await _fw_query(query_paths)
                    else:
                        fw_data = {"_summary": fw_state}
                    yield _sse_auto({"level": "INFO", "msg": f"[{case_id}] 调用 AI 分析 YAML case..."})
                    analysis = await _ai_fix_yaml_case(
                        case_id, all_cases[case_id], case_out, fw_data, attempt
                    )
                    last_root_cause = analysis.get("root_cause", "")
                    last_fix = analysis.get("fix_description", "")

                    yield _sse_auto({
                        "level": "INFO",
                        "msg": f"[{case_id}] AI 分析：{last_root_cause} | 修复：{last_fix}",
                    })

                    if not analysis.get("fix_needed") or not analysis.get("fixed_case"):
                        yield _sse_auto({"level": "WARN", "msg": f"[{case_id}] AI 判断无需修改，跳过"})
                        break

                    # Replace the case dict in-memory and write YAML back
                    fixed = analysis["fixed_case"]
                    fixed["id"] = case_id  # preserve id
                    # Strip any previous debug_log — will be overwritten at phase end
                    fixed.pop("debug_log", None)
                    all_cases[case_id] = fixed

                    saved = await _save_remote_yaml(all_cases)
                    if saved:
                        yield _sse_auto({"level": "INFO", "msg": f"[{case_id}] YAML 已更新，重新运行..."})
                    else:
                        yield _sse_auto({"level": "ERROR", "msg": f"[{case_id}] YAML 写入失败，跳过"})
                        # Restore original
                        all_cases = await _load_remote_yaml()
                        break

                if not case_passed:
                    if case_status.get(case_id) != "skipped_budget":
                        case_status[case_id] = "skipped_attempts"
                    yield _sse_auto({"level": "WARN", "msg": f"[{case_id}] 达到最大尝试次数，标记为跳过"})

                # Record debug note (always, for YAML writeback)
                final_status = case_status.get(case_id, "skipped_attempts")
                case_debug_notes[case_id] = {
                    "error": last_error or "(no error captured)",
                    "root_cause": last_root_cause or "(unknown)",
                    "fix": last_fix or "(no fix applied)",
                    "status": final_status,
                }

            # Overwrite debug_log with latest session result only
            if case_debug_notes and all_cases:
                for cid, note in case_debug_notes.items():
                    if cid not in all_cases:
                        continue
                    all_cases[cid]["debug_log"] = note
                yield _sse_auto({"level": "INFO", "msg": "[Phase 2] 写入 debug_log 到 ai_cases.yaml..."})
                await _save_remote_yaml(all_cases)
                yield _sse_auto({"level": "INFO", "msg": "[Phase 2] debug_log 写入完成"})

        # ════════════════════════════════════════════════════════════════
        # Phase 3 — Final full verification
        # ════════════════════════════════════════════════════════════════
        yield _sse_auto({"level": "INFO", "msg": "[Phase 3] 执行最终完整 pytest 验证..."})
        final_output, final_exit = await _run_pytest()
        final_failed = _parse_parametrize_ids("FAILED", final_output)
        final_passed = _parse_parametrize_ids("PASSED", final_output)

        for c in final_passed:
            if c not in case_status:
                case_status[c] = "already_passed"

        exit_reason = "token_budget" if token_used >= token_budget else "completed"

        yield _sse_auto({
            "level": "DONE",
            "msg": "自动调试完成",
            "result": {
                "total": len(case_status),
                "final_passed": len(final_passed),
                "final_failed": len(final_failed),
                "cases": case_status,
                "token_used": token_used,
                "ai_calls": ai_calls,
                "exit_reason": exit_reason,
                "yaml_updated": bool(case_debug_notes),
            },
        })

    return StreamingResponse(_stream(), media_type="text/event-stream",
                             headers={"X-Accel-Buffering": "no"})


@router.get("/worker-scripts/{path:path}", include_in_schema=False)
async def serve_worker_script(
    path: str,
    db: AsyncSession = Depends(get_db),
):
    from fastapi.responses import Response as _Response
    result = await db.execute(
        select(Script).where(Script.file_path.ilike(f"%{path.lstrip('/')}%"))
    )
    script = result.scalar_one_or_none()
    if not script or not script.content:
        raise HTTPException(404, "Script not found")
    return _Response(content=script.content, media_type="text/plain")


@router.post("/automation/messages/{msg_id}/auto-fix-bg")
async def auto_fix_bg(
    msg_id: int,
    body: AutoFixRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    msg = await db.get(Message, msg_id)
    if not msg:
        raise HTTPException(404, "Message not found")
    fix_id = str(uuid.uuid4())
    return {"fix_session_id": fix_id, "status": "started", "message_id": msg_id}


# ─────────────────────────── SCRIPTS ──────────────────────────────────────────

@router.get("/automation/scripts", response_model=list[ScriptRead])
async def list_scripts(
    product_id: Optional[int] = None,
    script_type: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = select(Script)
    if product_id:
        q = q.where(Script.product_id == product_id)
    if script_type:
        q = q.where(Script.script_type == script_type)
    result = await db.execute(q.order_by(Script.created_at.desc()))
    return result.scalars().all()


@router.post("/automation/scripts", response_model=ScriptRead)
async def create_script(
    body: ScriptCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    script = Script(**body.model_dump(), created_by=current_user.id)
    db.add(script)
    await db.commit()
    await db.refresh(script)
    return script


@router.get("/automation/scripts/{script_id}", response_model=ScriptRead)
async def get_script(
    script_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    script = await db.get(Script, script_id)
    if not script:
        raise HTTPException(404, "Script not found")
    return script


@router.patch("/automation/scripts/{script_id}", response_model=ScriptRead)
async def patch_script(
    script_id: int,
    body: ScriptPatch,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    script = await db.get(Script, script_id)
    if not script:
        raise HTTPException(404, "Script not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(script, k, v)
    await db.commit()
    await db.refresh(script)
    return script


@router.post("/automation/scripts/{script_id}/commit")
async def commit_script(
    script_id: int,
    body: GitCommitRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    script = await db.get(Script, script_id)
    if not script:
        raise HTTPException(404, "Script not found")
    return {"ok": True, "commit_hash": str(uuid.uuid4())[:8], "message": body.message}


@router.post("/automation/scripts/{script_id}/schedule")
async def schedule_script(
    script_id: int,
    cron_expression: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    script = await db.get(Script, script_id)
    if not script:
        raise HTTPException(404, "Script not found")
    sched = Schedule(name=f"Script {script_id}", cron_expression=cron_expression)
    db.add(sched)
    await db.commit()
    await db.refresh(sched)
    script.schedule_id = sched.id
    await db.commit()
    return {"schedule_id": sched.id, "cron": cron_expression}


@router.post("/automation/scripts/apply-markers")
async def apply_markers(
    content: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Use GLM to add test markers/tags to content
    result = await ai_client.chat(
        [{"role": "user", "content": f"Add appropriate test markers and tags to this test script:\n\n{content}"}],
        system_prompt="You are a test automation expert. Return only the modified script without explanation.",
    )
    return {"content": result["content"]}


@router.post("/automation/scripts/convert")
async def convert_script(
    body: ScriptConvertRequest,
    current_user: User = Depends(get_current_user),
):
    result = await ai_client.chat(
        [{"role": "user", "content": (
            f"Convert this {body.from_framework} test script to {body.to_framework}:\n\n"
            f"```\n{body.content}\n```\n\nReturn only the converted script."
        )}],
        system_prompt="You are a test automation expert specializing in test framework migration.",
    )
    return {"content": result["content"], "framework": body.to_framework}


@router.post("/automation/scripts/scan-folder")
async def scan_folder(
    body: ScanFolderRequest,
    current_user: User = Depends(get_current_user),
):
    import os
    files = []
    if os.path.exists(body.folder_path):
        for root, dirs, fnames in os.walk(body.folder_path):
            if not body.recursive:
                dirs.clear()
            for f in fnames:
                if f.endswith((".py", ".robot", ".sh", ".yml", ".yaml")):
                    files.append(os.path.join(root, f))
    return {"files": files, "count": len(files), "folder": body.folder_path}


@router.post("/automation/scripts/scan-hardcoded")
async def scan_hardcoded(
    content: str,
    current_user: User = Depends(get_current_user),
):
    result = await ai_client.chat(
        [{"role": "user", "content": f"Identify all hardcoded values (IPs, passwords, hostnames, ports) in:\n\n{content}"}],
        system_prompt="You are a security code reviewer. Return a JSON list of findings with {line, value, type}.",
    )
    return {"findings": result["content"]}


@router.get("/automation/scripts/sync-folders")
async def get_sync_folders(current_user: User = Depends(get_current_user)):
    return {"folders": []}


@router.post("/automation/scripts/sync-folders")
async def sync_folders(
    folder_path: str,
    current_user: User = Depends(get_current_user),
):
    return {"ok": True, "folder": folder_path, "synced": 0}


# ─────────────────────────── TEMPLATES ────────────────────────────────────────

@router.get("/automation/templates", response_model=list[TemplateRead])
async def list_templates(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(ScriptTemplate).where(ScriptTemplate.is_active == True))
    return result.scalars().all()


@router.post("/automation/templates", response_model=TemplateRead)
async def create_template(
    body: TemplateCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tmpl = ScriptTemplate(**body.model_dump())
    db.add(tmpl)
    await db.commit()
    await db.refresh(tmpl)
    return tmpl


@router.get("/automation/templates/preview")
async def preview_template(
    template_id: int,
    variables: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tmpl = await db.get(ScriptTemplate, template_id)
    if not tmpl:
        raise HTTPException(404, "Template not found")
    return {"content": tmpl.content, "framework": tmpl.framework}


@router.post("/automation/templates/rebuild-all")
async def rebuild_all_templates(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return {"ok": True, "rebuilt": 0}


@router.put("/automation/templates/{tmpl_id}", response_model=TemplateRead)
async def update_template(
    tmpl_id: int,
    body: TemplateCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tmpl = await db.get(ScriptTemplate, tmpl_id)
    if not tmpl:
        raise HTTPException(404, "Template not found")
    for k, v in body.model_dump().items():
        setattr(tmpl, k, v)
    await db.commit()
    await db.refresh(tmpl)
    return tmpl


@router.delete("/automation/templates/{tmpl_id}", status_code=204)
async def delete_template(
    tmpl_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tmpl = await db.get(ScriptTemplate, tmpl_id)
    if not tmpl:
        raise HTTPException(404, "Template not found")
    await db.delete(tmpl)
    await db.commit()


@router.post("/automation/templates/{tmpl_id}/build")
async def build_template(
    tmpl_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tmpl = await db.get(ScriptTemplate, tmpl_id)
    if not tmpl:
        raise HTTPException(404, "Template not found")
    return {"ok": True, "build_id": str(uuid.uuid4())[:8]}


@router.get("/automation/templates/{tmpl_id}/builds")
async def get_template_builds(
    tmpl_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return {"builds": []}


# ─────────────────────────── PRODUCTS ─────────────────────────────────────────

@router.get("/automation/products", response_model=list[ProductRead])
async def list_products(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(Product).where(Product.is_active == True))
    return result.scalars().all()


@router.post("/automation/products", response_model=ProductRead)
async def create_product(
    body: ProductCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    product = Product(**body.model_dump())
    db.add(product)
    await db.commit()
    await db.refresh(product)
    return product


@router.get("/automation/products/capabilities")
async def list_all_capabilities(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(Product))
    products = result.scalars().all()
    caps = {}
    for p in products:
        caps[p.name] = p.capabilities or []
    return caps


@router.post("/automation/products/capabilities")
async def create_capability(
    name: str,
    capability: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return {"ok": True, "name": name, "capability": capability}


@router.get("/automation/products/{product_id}", response_model=ProductRead)
async def get_product(
    product_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    p = await db.get(Product, product_id)
    if not p:
        raise HTTPException(404, "Product not found")
    return p


@router.patch("/automation/products/{product_id}", response_model=ProductRead)
async def patch_product(
    product_id: int,
    body: ProductPatch,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    p = await db.get(Product, product_id)
    if not p:
        raise HTTPException(404, "Product not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    await db.commit()
    await db.refresh(p)
    return p


@router.delete("/automation/products/{product_id}", status_code=204)
async def delete_product(
    product_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    p = await db.get(Product, product_id)
    if not p:
        raise HTTPException(404, "Product not found")
    p.is_active = False
    await db.commit()


@router.put("/automation/products/{product_name}/capabilities")
async def update_product_capabilities(
    product_name: str,
    capabilities: list[dict],
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(Product).where(Product.name == product_name))
    p = result.scalar_one_or_none()
    if not p:
        raise HTTPException(404, "Product not found")
    p.capabilities = capabilities
    await db.commit()
    return {"ok": True}


# ─────────────────────────── EXECUTION HISTORY ────────────────────────────────

@router.get("/automation/execution-history", response_model=list[ExecutionRead])
async def get_execution_history(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = select(Execution)
    if status:
        q = q.where(Execution.status == status)
    q = q.order_by(Execution.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(q)
    return result.scalars().all()


@router.delete("/automation/execution-history", status_code=204)
async def clear_execution_history(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await db.execute(delete(Execution))
    await db.commit()


@router.get("/automation/execution-history/batches")
async def get_batches(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Execution.batch_id, sqlfunc.count(Execution.id).label("count"))
        .where(Execution.batch_id.isnot(None))
        .group_by(Execution.batch_id)
    )
    rows = result.all()
    return [{"batch_id": r[0], "count": r[1]} for r in rows]


@router.get("/automation/executions/{execution_id}", response_model=ExecutionRead)
async def get_execution(
    execution_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ex = await db.get(Execution, execution_id)
    if not ex:
        raise HTTPException(404, "Execution not found")
    return ex


@router.get("/automation/mq-queue-stats")
async def get_mq_queue_stats(
    current_user: User = Depends(get_current_user),
):
    """Proxy RabbitMQ Management API queue stats for the frontend MQ monitor."""
    import httpx
    from app.core.config import settings
    # Parse RabbitMQ management host from RABBITMQ_URL: amqp://guest:guest@rabbitmq:5672/
    # Management API runs on port 15672
    rmq_url = settings.RABBITMQ_URL  # amqp://guest:guest@host:5672/
    try:
        parts = rmq_url.replace("amqp://", "").split("@")
        creds = parts[0]  # guest:guest
        host_port = parts[1].split(":")[0]  # host
        user, password = creds.split(":", 1)
    except Exception:
        user, password, host_port = "guest", "guest", "rabbitmq"
    mgmt_url = f"http://{host_port}:15672/api/queues"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(mgmt_url, auth=(user, password))
            resp.raise_for_status()
            queues = resp.json()
    except Exception as e:
        return {"error": str(e), "queues": []}
    result = []
    for q in queues:
        result.append({
            "name": q.get("name", ""),
            "messages": q.get("messages", 0),
            "messages_ready": q.get("messages_ready", 0),
            "messages_unacknowledged": q.get("messages_unacknowledged", 0),
            "consumers": q.get("consumers", 0),
            "state": q.get("state", ""),
        })
    return {"queues": result}


@router.post("/automation/executions/{execution_id}/auto-fix")
async def auto_fix_execution(
    execution_id: int,
    body: AutoFixRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ex = await db.get(Execution, execution_id)
    if not ex:
        raise HTTPException(404, "Execution not found")
    fix_id = str(uuid.uuid4())
    return {"fix_session_id": fix_id, "execution_id": execution_id}


@router.get("/automation/fix-sessions/{fix_session_id}/status")
async def get_fix_status(
    fix_session_id: str,
    current_user: User = Depends(get_current_user),
):
    return {"fix_session_id": fix_session_id, "status": "completed", "result": None}


@router.post("/automation/steps/{step_exec_id}/result")
async def submit_step_result(
    step_exec_id: int,
    body: StepResult,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    step = await db.get(StepExecution, step_exec_id)
    if not step:
        raise HTTPException(404, "Step not found")
    step.status = body.status
    step.output = body.output
    step.error = body.error
    step.duration_seconds = body.duration_seconds
    step.finished_at = datetime.now(timezone.utc)
    await db.commit()
    return {"ok": True}


# ─────────────────────────── WORKERS ──────────────────────────────────────────

@router.get("/automation/workers", response_model=list[WorkerRead])
async def list_workers(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(Worker).order_by(Worker.last_heartbeat.desc().nullslast()))
    workers = result.scalars().all()
    # Lazy staleness downgrade: heartbeat silent >60s (4× the 15s interval)
    # → mark offline on read. No background reaper needed; a fresh heartbeat
    # flips status back via the heartbeat endpoint.
    now = datetime.now(timezone.utc)
    changed = False
    for w in workers:
        if w.status in ("offline", "draining") or not w.last_heartbeat:
            continue
        hb = w.last_heartbeat
        if hb.tzinfo is None:
            hb = hb.replace(tzinfo=timezone.utc)
        if (now - hb).total_seconds() > 60:
            w.status = "offline"
            changed = True
    if changed:
        await db.commit()
    return workers


@router.post("/automation/workers/register", response_model=WorkerRead)
async def register_worker(
    body: WorkerRegister,
    db: AsyncSession = Depends(get_db),
):
    # Upsert
    result = await db.execute(select(Worker).where(Worker.worker_id == body.worker_id))
    worker = result.scalar_one_or_none()
    if worker:
        for k, v in body.model_dump(exclude_unset=True).items():
            setattr(worker, k, v)
        worker.status = "online"
        worker.last_heartbeat = datetime.now(timezone.utc)
    else:
        worker = Worker(**body.model_dump(), status="online", last_heartbeat=datetime.now(timezone.utc))
        db.add(worker)
    await db.commit()
    await db.refresh(worker)
    return worker


@router.delete("/automation/workers/{worker_id}", status_code=204)
async def remove_worker(
    worker_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(Worker).where(Worker.worker_id == worker_id))
    w = result.scalar_one_or_none()
    if not w:
        raise HTTPException(404, "Worker not found")
    await db.delete(w)
    await db.commit()


@router.post("/automation/workers/{worker_id}/drain")
async def drain_worker(
    worker_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(Worker).where(Worker.worker_id == worker_id))
    w = result.scalar_one_or_none()
    if not w:
        raise HTTPException(404, "Worker not found")
    w.drain_mode = True
    w.status = "draining"
    await db.commit()
    return {"ok": True, "worker_id": worker_id}


@router.post("/automation/workers/{worker_id}/heartbeat")
async def worker_heartbeat(
    worker_id: str,
    body: WorkerHeartbeat,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Worker).where(Worker.worker_id == worker_id))
    w = result.scalar_one_or_none()
    if not w:
        # Auto-register worker on first heartbeat
        w = Worker(
            worker_id=worker_id,
            status=body.status or "online",
            last_heartbeat=datetime.now(timezone.utc),
        )
        db.add(w)
    else:
        w.last_heartbeat = datetime.now(timezone.utc)
        if body.status:
            w.status = body.status
    await db.commit()
    return {"ok": True}


@router.get("/automation/workers/{worker_id}/history")
async def worker_history(
    worker_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Execution).where(Execution.worker_id == worker_id).order_by(Execution.created_at.desc()).limit(50)
    )
    execs = result.scalars().all()
    return {"worker_id": worker_id, "executions": [{"id": e.id, "status": e.status, "created_at": e.created_at.isoformat()} for e in execs]}


@router.post("/automation/workers/{worker_id}/results")
async def submit_worker_results(
    worker_id: str,
    execution_id: int,
    status: str,
    output: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ex = await db.get(Execution, execution_id)
    if ex:
        ex.status = status
        ex.output = output
        ex.finished_at = datetime.now(timezone.utc)
        await db.commit()
    return {"ok": True}


# ─────────────────────────── SUITE ISSUES ─────────────────────────────────────

@router.get("/automation/suite-issues", response_model=list[SuiteIssueRead])
async def list_suite_issues(
    status: Optional[str] = None,
    severity: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = select(SuiteIssue)
    if status:
        q = q.where(SuiteIssue.status == status)
    if severity:
        q = q.where(SuiteIssue.severity == severity)
    result = await db.execute(q.order_by(SuiteIssue.created_at.desc()))
    return result.scalars().all()


@router.post("/automation/suite-issues/bulk-delete", status_code=204)
async def bulk_delete_issues(
    ids: list[int],
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    for issue_id in ids:
        issue = await db.get(SuiteIssue, issue_id)
        if issue:
            await db.delete(issue)
    await db.commit()


@router.patch("/automation/suite-issues/{issue_id}", response_model=SuiteIssueRead)
async def patch_issue(
    issue_id: int,
    body: SuiteIssuePatch,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    issue = await db.get(SuiteIssue, issue_id)
    if not issue:
        raise HTTPException(404, "Issue not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(issue, k, v)
    await db.commit()
    await db.refresh(issue)
    return issue


@router.delete("/automation/suite-issues/{issue_id}", status_code=204)
async def delete_issue(
    issue_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    issue = await db.get(SuiteIssue, issue_id)
    if not issue:
        raise HTTPException(404, "Issue not found")
    await db.delete(issue)
    await db.commit()


@router.post("/automation/suite-issues/{issue_id}/dismiss")
async def dismiss_issue(
    issue_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    issue = await db.get(SuiteIssue, issue_id)
    if not issue:
        raise HTTPException(404, "Issue not found")
    issue.status = "dismissed"
    await db.commit()
    return {"ok": True}


@router.post("/automation/suite-issues/{issue_id}/resolve")
async def resolve_issue(
    issue_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    issue = await db.get(SuiteIssue, issue_id)
    if not issue:
        raise HTTPException(404, "Issue not found")
    issue.status = "resolved"
    await db.commit()
    return {"ok": True}


@router.post("/automation/suite-issues/{issue_id}/retrigger")
async def retrigger_issue(
    issue_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    issue = await db.get(SuiteIssue, issue_id)
    if not issue:
        raise HTTPException(404, "Issue not found")
    execution = Execution(status="pending", triggered_by=current_user.id)
    db.add(execution)
    await db.commit()
    await db.refresh(execution)
    return {"ok": True, "execution_id": execution.id}


@router.post("/automation/suite-issues/{issue_id}/ensure-conversation")
async def ensure_conversation(
    issue_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    issue = await db.get(SuiteIssue, issue_id)
    if not issue:
        raise HTTPException(404, "Issue not found")
    if issue.conversation_id:
        return {"conversation_id": issue.conversation_id}
    conv = Conversation(
        title=f"Fix: {issue.title[:80]}",
        user_id=current_user.id,
    )
    db.add(conv)
    await db.commit()
    await db.refresh(conv)
    issue.conversation_id = conv.id
    await db.commit()
    return {"conversation_id": conv.id}


@router.get("/automation/suite-issues/{issue_id}/message-id")
async def get_issue_message_id(
    issue_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    issue = await db.get(SuiteIssue, issue_id)
    if not issue:
        raise HTTPException(404, "Issue not found")
    return {"message_id": None, "conversation_id": issue.conversation_id}


# ─────────────────────────── SCHEDULES ────────────────────────────────────────

@router.get("/automation/schedules", response_model=list[ScheduleRead])
async def list_schedules(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(Schedule).order_by(Schedule.created_at.desc()))
    return result.scalars().all()


@router.patch("/automation/schedules/{sched_id}", response_model=ScheduleRead)
async def patch_schedule(
    sched_id: int,
    body: SchedulePatch,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    sched = await db.get(Schedule, sched_id)
    if not sched:
        raise HTTPException(404, "Schedule not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(sched, k, v)
    await db.commit()
    await db.refresh(sched)
    return sched


@router.delete("/automation/schedules/{sched_id}", status_code=204)
async def delete_schedule(
    sched_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    sched = await db.get(Schedule, sched_id)
    if not sched:
        raise HTTPException(404, "Schedule not found")
    await db.delete(sched)
    await db.commit()


# ─────────────────────────── TEST DATA ────────────────────────────────────────

@router.get("/automation/testdata", response_model=list[TestDataRead])
async def list_testdata(
    category: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = select(TestData)
    if category:
        q = q.where(TestData.category == category)
    result = await db.execute(q.order_by(TestData.created_at.desc()))
    return result.scalars().all()


@router.post("/automation/testdata", response_model=TestDataRead)
async def create_testdata(
    body: TestDataCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    td = TestData(**body.model_dump(), created_by=current_user.id)
    db.add(td)
    await db.commit()
    await db.refresh(td)
    return td


@router.get("/automation/testdata/categories")
async def get_testdata_categories(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(TestData.category).where(TestData.category.isnot(None)).distinct()
    )
    return {"categories": [r[0] for r in result.all()]}


@router.get("/automation/testdata/search")
async def search_testdata(
    q: str = "",
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from sqlalchemy import or_
    result = await db.execute(
        select(TestData).where(
            or_(TestData.name.ilike(f"%{q}%"), TestData.description.ilike(f"%{q}%"))
        ).limit(20)
    )
    return result.scalars().all()


@router.get("/automation/testdata/{td_id}", response_model=TestDataRead)
async def get_testdata(
    td_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    td = await db.get(TestData, td_id)
    if not td:
        raise HTTPException(404, "TestData not found")
    return td


@router.patch("/automation/testdata/{td_id}", response_model=TestDataRead)
async def patch_testdata(
    td_id: int,
    body: TestDataPatch,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    td = await db.get(TestData, td_id)
    if not td:
        raise HTTPException(404, "TestData not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(td, k, v)
    await db.commit()
    await db.refresh(td)
    return td


@router.delete("/automation/testdata/{td_id}", status_code=204)
async def delete_testdata(
    td_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    td = await db.get(TestData, td_id)
    if not td:
        raise HTTPException(404, "TestData not found")
    await db.delete(td)
    await db.commit()


@router.post("/automation/testdata/{td_id}/use", response_model=TestDataRead)
async def use_testdata(
    td_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    td = await db.get(TestData, td_id)
    if not td:
        raise HTTPException(404, "TestData not found")
    td.use_count = (td.use_count or 0) + 1
    await db.commit()
    await db.refresh(td)
    return td


# ─────────────────────────── WORKFLOWS ────────────────────────────────────────

@router.get("/automation/workflows/executions")
async def list_workflow_executions(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Execution).where(Execution.batch_id.isnot(None)).order_by(Execution.created_at.desc()).limit(50)
    )
    return result.scalars().all()


@router.get("/automation/workflows/executions/{exec_id}")
async def get_workflow_execution(
    exec_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ex = await db.get(Execution, exec_id)
    if not ex:
        raise HTTPException(404, "Not found")
    return ex


@router.get("/automation/workflows/executions/{exec_id}/context")
async def get_workflow_execution_context(
    exec_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return {"exec_id": exec_id, "context": {}}


@router.post("/automation/workflows/generate")
async def generate_workflow(
    body: WorkflowGenerateRequest,
    current_user: User = Depends(get_current_user),
):
    result = await ai_client.chat(
        [{"role": "user", "content": (
            f"Generate a {body.framework} test workflow for: {body.description}\n"
            f"Include test cases, setup, and teardown sections."
        )}],
        system_prompt="You are an expert test automation engineer. Generate well-structured test workflows.",
    )
    return {"content": result["content"], "framework": body.framework, "description": body.description}


@router.post("/automation/workflows/match-containers")
async def match_containers(
    body: WorkflowMatchContainersRequest,
    current_user: User = Depends(get_current_user),
):
    return {"matched": [], "requirements": body.requirements}


@router.post("/automation/workflows/{workflow_id}/execute")
async def execute_workflow(
    workflow_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    batch_id = str(uuid.uuid4())
    execution = Execution(batch_id=batch_id, status="pending", triggered_by=current_user.id)
    db.add(execution)
    await db.commit()
    await db.refresh(execution)
    return {"execution_id": execution.id, "batch_id": batch_id}


# ─────────────────────────── GIT ──────────────────────────────────────────────

_GIT_REPO_PATH = "/tmp/sonicautox-git-repo"


def _git_cmd(cmd: str) -> dict:
    import subprocess
    import os
    os.makedirs(_GIT_REPO_PATH, exist_ok=True)
    result = subprocess.run(
        cmd, shell=True, cwd=_GIT_REPO_PATH,
        capture_output=True, text=True, timeout=30
    )
    return {"stdout": result.stdout, "stderr": result.stderr, "exit_code": result.returncode}


@router.get("/automation/git/projects")
async def git_projects(current_user: User = Depends(get_current_user)):
    return {"projects": [{"name": "sonicautox-scripts", "path": _GIT_REPO_PATH}]}


@router.get("/automation/git/tree")
async def git_tree(path: str = ".", current_user: User = Depends(get_current_user)):
    import os
    items = []
    full_path = os.path.join(_GIT_REPO_PATH, path.lstrip("/"))
    if os.path.exists(full_path):
        for entry in os.scandir(full_path):
            items.append({"name": entry.name, "type": "dir" if entry.is_dir() else "file", "path": entry.path})
    return {"tree": items, "path": path}


@router.get("/automation/git/file")
async def git_file(path: str, current_user: User = Depends(get_current_user)):
    import os
    full_path = os.path.join(_GIT_REPO_PATH, path.lstrip("/"))
    if not os.path.exists(full_path):
        raise HTTPException(404, "File not found")
    with open(full_path) as f:
        content = f.read()
    return {"path": path, "content": content}


@router.post("/automation/git/commit")
async def git_commit(body: GitCommitRequest, current_user: User = Depends(get_current_user)):
    r = _git_cmd(f'git add -A && git commit -m "{body.message}"')
    return r


@router.get("/automation/git/commit/{commit_hash}")
async def git_commit_detail(commit_hash: str, current_user: User = Depends(get_current_user)):
    r = _git_cmd(f"git show --stat {commit_hash}")
    return r


@router.get("/automation/git/commits")
async def git_commits(current_user: User = Depends(get_current_user)):
    r = _git_cmd("git log --oneline -20")
    return {"commits": r["stdout"].splitlines()}


@router.post("/automation/git/initialize")
async def git_initialize(current_user: User = Depends(get_current_user)):
    r = _git_cmd("git init && git config user.email 'sonicautox@local' && git config user.name 'SonicAutoX'")
    return r


@router.post("/automation/git/pull")
async def git_pull(current_user: User = Depends(get_current_user)):
    r = _git_cmd("git pull")
    return r


@router.post("/automation/git/push")
async def git_push(current_user: User = Depends(get_current_user)):
    r = _git_cmd("git push")
    return r


@router.post("/automation/git/remote")
async def set_git_remote(body: GitRemoteRequest, current_user: User = Depends(get_current_user)):
    r = _git_cmd(f"git remote set-url origin {body.url} || git remote add origin {body.url}")
    return r


@router.get("/automation/git/remote")
async def get_git_remote(current_user: User = Depends(get_current_user)):
    r = _git_cmd("git remote -v")
    return r


@router.get("/automation/git/remote/status")
async def git_remote_status(current_user: User = Depends(get_current_user)):
    r = _git_cmd("git status -sb")
    return r


@router.get("/automation/git/status")
async def git_status(current_user: User = Depends(get_current_user)):
    r = _git_cmd("git status --porcelain")
    return r


# ─────────────────────────── SEARCH ───────────────────────────────────────────

@router.get("/automation/search/conversations")
async def search_conversations(
    q: str = "",
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Conversation).where(Conversation.title.ilike(f"%{q}%")).limit(20)
    )
    return result.scalars().all()


@router.get("/automation/search/messages")
async def search_messages(
    q: str = "",
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Message).where(Message.content.ilike(f"%{q}%")).limit(20)
    )
    return result.scalars().all()


@router.get("/automation/search/scripts")
async def search_scripts(
    q: str = "",
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Script).where(Script.name.ilike(f"%{q}%")).limit(20)
    )
    return result.scalars().all()


@router.get("/automation/search/suggestions")
async def get_suggestions(
    q: str = "",
    current_user: User = Depends(get_current_user),
):
    return {"suggestions": []}


# ─────────────────────────── SHARING ──────────────────────────────────────────

@router.get("/automation/sharing/admin/all-conversations")
async def admin_all_conversations(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.is_superuser:
        raise HTTPException(403, "Admin only")
    result = await db.execute(select(Conversation).where(Conversation.is_shared == True))
    return result.scalars().all()


@router.get("/automation/sharing/conversations/by-token/{token}")
async def get_shared_conversation(
    token: str,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Conversation).where(Conversation.share_token == token))
    conv = result.scalar_one_or_none()
    if not conv:
        raise HTTPException(404, "Shared conversation not found")
    return conv


@router.get("/automation/sharing/conversations/by-token/{token}/messages")
async def get_shared_messages(
    token: str,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Conversation).where(Conversation.share_token == token))
    conv = result.scalar_one_or_none()
    if not conv:
        raise HTTPException(404, "Not found")
    msgs = await db.execute(
        select(Message).where(Message.conversation_id == conv.id).order_by(Message.created_at)
    )
    return msgs.scalars().all()


@router.post("/automation/sharing/conversations/{conv_id}/share")
async def share_conversation(
    conv_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = await db.get(Conversation, conv_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")
    import secrets
    conv.is_shared = True
    conv.share_token = secrets.token_urlsafe(32)
    await db.commit()
    return {"share_token": conv.share_token, "is_shared": True}


@router.delete("/automation/sharing/conversations/{conv_id}/share", status_code=204)
async def unshare_conversation(
    conv_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = await db.get(Conversation, conv_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")
    conv.is_shared = False
    conv.share_token = None
    await db.commit()


# ─────────────────────────── DISCOVERY ────────────────────────────────────────

@router.post("/automation/discovery/analyze-script")
async def analyze_script(
    body: DiscoveryAnalyzeRequest,
    current_user: User = Depends(get_current_user),
):
    result = await ai_client.chat(
        [{"role": "user", "content": f"Analyze this {body.script_type} script and identify:\n1. Test cases\n2. Dependencies\n3. Potential issues\n\n```\n{body.content}\n```"}],
        system_prompt="You are a test automation expert. Return structured analysis.",
    )
    return {"analysis": result["content"], "script_type": body.script_type}


@router.post("/automation/discovery/scan")
async def discovery_scan(
    body: DiscoveryScanRequest,
    current_user: User = Depends(get_current_user),
):
    import os
    results = []
    if os.path.exists(body.folder_path):
        for root, dirs, files in os.walk(body.folder_path):
            level = root.replace(body.folder_path, "").count(os.sep)
            if level >= body.depth:
                dirs.clear()
            for f in files:
                if f.endswith((".py", ".robot", ".sh")):
                    results.append({"file": os.path.join(root, f), "type": f.rsplit(".", 1)[-1]})
    return {"results": results, "count": len(results)}


# ─────────────────────────── PREDICTIONS / AUTOSCALER ────────────────────────

@router.post("/automation/predictions/execution")
async def predict_execution(
    body: PredictionRequest,
    current_user: User = Depends(get_current_user),
):
    return {"predicted_duration_seconds": 60, "confidence": 0.7, "estimated_cost": 0.01}


@router.post("/automation/autoscaler/analyze")
async def autoscaler_analyze(
    current_user: User = Depends(get_current_user),
):
    return {"recommendation": "current_capacity_sufficient", "scale_factor": 1.0}


@router.get("/automation/autoscaler/history")
async def autoscaler_history(current_user: User = Depends(get_current_user)):
    return {"history": []}


@router.get("/automation/autoscaler/stats")
async def autoscaler_stats(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    worker_count_result = await db.execute(
        select(sqlfunc.count(Worker.id)).where(Worker.status == "online")
    )
    worker_count = worker_count_result.scalar() or 0
    return {"online_workers": worker_count, "queue_depth": 0, "utilization": 0.0}


@router.get("/automation/orchestrator/health")
async def orchestrator_health(current_user: User = Depends(get_current_user)):
    return {"status": "healthy", "version": "1.0.0", "model": ai_client._DEFAULT_MODEL}


# ─────────────────────────── QUALITY / REPORTS / JOBS ─────────────────────────

@router.get("/automation/quality/dashboard")
async def quality_dashboard(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    total_result = await db.execute(select(sqlfunc.count(Execution.id)))
    total = total_result.scalar() or 0
    success_result = await db.execute(select(sqlfunc.count(Execution.id)).where(Execution.status == "success"))
    success = success_result.scalar() or 0
    failed_result = await db.execute(select(sqlfunc.count(Execution.id)).where(Execution.status == "failed"))
    failed = failed_result.scalar() or 0
    return {
        "total_executions": total,
        "success_count": success,
        "failed_count": failed,
        "pass_rate": round(success / total * 100, 1) if total > 0 else 0,
    }


@router.get("/automation/reports/{job_id}")
async def get_report(job_id: str, current_user: User = Depends(get_current_user)):
    return {"job_id": job_id, "status": "completed", "result": None}


class PublishJobRequest(BaseModel):
    os_type: str = "linux"
    script_type: str = "pytest"
    zone: str = "lan"
    testbed_id: Optional[int] = None
    test_suite_path: str
    priority: int = 5
    queue_name: Optional[str] = None  # override; derived if None
    extra: Optional[dict] = None


@router.post("/automation/jobs/publish")
async def publish_job_to_mq(
    body: PublishJobRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    queue_name = body.queue_name or f"{body.os_type}_{body.script_type}_{body.zone}"
    job_id = str(uuid.uuid4())
    job = {
        "job_id": job_id,
        "os_type": body.os_type,
        "script_type": body.script_type,
        "zone": body.zone,
        "testbed_id": body.testbed_id,
        "test_suite": body.test_suite_path,
        "priority": body.priority,
        "triggered_by": current_user.username,
        **(body.extra or {}),
    }
    execution = Execution(
        conversation_id=None,
        message_id=None,
        testbed_id=body.testbed_id,
        worker_id=None,
        status="queued",
        batch_id=job_id,
        triggered_by=current_user.id,
    )
    db.add(execution)
    await db.commit()
    await db.refresh(execution)
    job["execution_id"] = execution.id
    try:
        from app.core.rabbitmq import publish_job
        await publish_job(queue_name, job)
    except Exception as e:
        execution.output = f"RabbitMQ publish failed: {e}"
        execution.status = "failed"
        await db.commit()
    return {"job_id": job_id, "execution_id": execution.id, "queue": queue_name, "status": execution.status}


@router.get("/automation/jobs/result/{job_id}")
async def get_job_result(job_id: str, current_user: User = Depends(get_current_user)):
    return {"job_id": job_id, "status": "completed", "result": None}


# ─────────────────────────── PROJECTS / GITLAB ────────────────────────────────

@router.post("/automation/projects/create")
async def create_project(
    name: str,
    current_user: User = Depends(get_current_user),
):
    return {"ok": True, "name": name, "project_id": str(uuid.uuid4())[:8]}


@router.get("/automation/projects/{product_id}/gitlab-status")
async def gitlab_status(
    product_id: int,
    current_user: User = Depends(get_current_user),
):
    return {"product_id": product_id, "gitlab_connected": False}


# ─────────────────────────── LEGACY ───────────────────────────────────────────

@router.get("/automation/legacy/projects")
async def legacy_projects(current_user: User = Depends(get_current_user)):
    return {"projects": []}


@router.post("/automation/legacy/scan")
async def legacy_scan(folder_path: str, current_user: User = Depends(get_current_user)):
    return {"scanned": 0, "folder": folder_path}


@router.post("/automation/legacy/refactor")
async def legacy_refactor(
    content: str,
    target_framework: str = "robot",
    current_user: User = Depends(get_current_user),
):
    result = await ai_client.chat(
        [{"role": "user", "content": f"Refactor this legacy test code to {target_framework}:\n\n{content}"}],
        system_prompt="You are a test automation expert. Return only the refactored code.",
    )
    return {"content": result["content"], "framework": target_framework}


# ─────────────────────────── KNOWLEDGE BASE ───────────────────────────────────

_DEFAULT_KNOWLEDGE_SEED = [
    {
        "category": "sonicos_rules", "key": "payload_wrapping",
        "title": "POST/PUT/PATCH payload 必须使用资源数组包装",
        "content": 'SonicOS REST API 的 POST/PUT/PATCH payload 格式统一为：{ "<resource_key>": [ { <resource_fields> } ] }，例如 zones 的 POST payload：{"zones": [{"name": "test_zone", "security_type": "trusted"}]}。禁止使用扁平结构 {"name": "...", "comment": "..."}。',
        "test_module": "api", "applies_to": "both", "sort_order": 1,
    },
    {
        "category": "sonicos_rules", "key": "error_400_not_404",
        "title": "不存在资源返回 400（E_NO_MATCH），不是 404",
        "content": 'SonicOS 对按 name/uuid 查询不存在的资源，返回 HTTP 400（错误码 E_NO_MATCH），而非 404。所有"查询不存在资源"的负向用例 expected_status 应为 400，不是 404。',
        "test_module": "api", "applies_to": "both", "sort_order": 2,
    },
    {
        "category": "sonicos_rules", "key": "real_resource_names",
        "title": "GET by name/uuid 必须使用真实存在的内置资源名",
        "content": "带路径参数的 GET 正向用例（如 /name/{NAME}）必须使用真实存在的内置资源名称（如系统默认区域 LAN、WAN、DMZ 等），不得使用虚构的 abc123、test_zone（这类在防火墙上不存在，GET 会返回 400）。",
        "test_module": "api", "applies_to": "both", "sort_order": 3,
    },
    {
        "category": "sonicos_rules", "key": "reporting_bare_list",
        "title": "reporting/* 端点响应为裸 list，无 status 包装",
        "content": "/api/sonicos/reporting/* 端点响应体是裸数组（list），没有 {\"status\": ...} 包装。reporting 端点的用例不能有 expected_fields.status.success（会 KeyError）。reporting/name/{NAME} 有时忽略路径参数返回全量 list（HTTP 200），expected_status 应为 200。",
        "test_module": "api", "applies_to": "both", "sort_order": 4,
    },
    {
        "category": "sonicos_rules", "key": "required_fields",
        "title": "POST payload 中 name 为空字符串返回 400；必填字段不可省略",
        "content": "负向测试时，发送 name 为空字符串的 payload 应使用资源数组包装，expected_status 为 400。许多资源有类型字段（如 zones 的 security_type），POST 时若省略必填字段，SonicOS 返回 HTTP 500（E_ERROR），setup 和 POST 正向用例的 payload 必须包含资源的必填字段。",
        "test_module": "api", "applies_to": "both", "sort_order": 5,
    },
    {
        "category": "sonicos_rules", "key": "teardown_endpoint_format",
        "title": "teardown.endpoint 以 /sonicos/ 开头（去掉 /api 前缀）",
        "content": "teardown.endpoint 使用 /sonicos/ 开头（去掉 /api 前缀），例如：teardown: {method: DELETE, endpoint: \"/sonicos/zones/name/test_zone\"}。setup.endpoint 使用 /api/sonicos/ 开头。",
        "test_module": "api", "applies_to": "both", "sort_order": 6,
    },
    {
        "category": "sonicos_rules", "key": "post_pending_config",
        "title": "每次 PUT/POST/DELETE 后必须调用 post_pending_config() 提交变更",
        "content": "在 Python pytest 代码中，每次 PUT/POST/DELETE 修改防火墙配置后，必须立即调用 sonicos_api.post_pending_config() 提交变更。没有此调用则变更是 staged 状态，GET 验证步骤会读取旧配置。",
        "test_module": "api", "applies_to": "method2", "sort_order": 7,
    },
    {
        "category": "sonicos_rules", "key": "setup_teardown_rules",
        "title": "setup 和 teardown 使用规则",
        "content": "setup 用于在执行本用例前先创建被操作的资源。必须写 setup 的场景：DELETE 端点（需要先有资源才能删除）；PUT/PATCH 端点路径包含 /name/ 或 /uuid/（操作具名资源，需先创建）。不需要 setup 的场景：GET 端点（只读）、POST 创建端点（自身就是创建）、PUT/PATCH 集合端点（路径不含 /name/ /uuid/）、负向用例。teardown 规则：POST 创建用例必须有 teardown（DELETE 对应资源）；DELETE 用例 teardown 为 null；GET 用例 teardown 为 null。",
        "test_module": "api", "applies_to": "both", "sort_order": 8,
    },
    # ── Few-shot YAML examples (used by Firewall API page generate, category=few_shot) ──
    {
        "category": "few_shot", "key": "get_list_example",
        "title": "GET list 端点示例",
        "content": 'get_list_example:\n  id: "get_list_example"\n  title: "获取全部资源列表"\n  initial: "防火墙正常运行"\n  steps:\n    - "发送 GET 请求到 /api/sonicos/resource"\n    - "验证响应状态码为 200"\n  result: "返回资源列表，status.success 为 true"\n  marks: [smoke, parallel_safe]\n  method: "GET"\n  endpoint: "/api/sonicos/resource"\n  expected_status: 200\n  expected_fields:\n    status.success: true',
        "test_module": "api", "applies_to": "method1", "sort_order": 101,
    },
    {
        "category": "few_shot", "key": "get_resource_by_name_example",
        "title": "GET by name 端点示例",
        "content": 'get_resource_by_name_example:\n  id: "get_resource_by_name_example"\n  title: "按名称获取资源"\n  initial: "防火墙正常运行，内置资源 default_item 存在"\n  steps:\n    - "发送 GET 请求到 /api/sonicos/resource/name/default_item"\n    - "验证响应状态码为 200"\n  result: "返回指定资源信息"\n  marks: [regression, parallel_safe]\n  method: "GET"\n  endpoint: "/api/sonicos/resource/name/default_item"\n  expected_status: 200\n  expected_fields:\n    status.success: true',
        "test_module": "api", "applies_to": "method1", "sort_order": 102,
    },
    {
        "category": "few_shot", "key": "create_resource_example",
        "title": "POST 创建资源示例",
        "content": 'create_resource_example:\n  id: "create_resource_example"\n  title: "创建新资源"\n  initial: "防火墙正常运行，test_resource 不存在"\n  steps:\n    - "发送 POST 请求到 /api/sonicos/resource，body 包含 resource 数组和必填字段"\n    - "验证响应状态码为 200"\n  result: "资源创建成功，status.success 为 true"\n  marks: [regression]\n  method: "POST"\n  endpoint: "/api/sonicos/resource"\n  payload:\n    resource:\n      - name: "test_resource"\n        comment: "auto test"\n  expected_status: 200\n  expected_fields:\n    status.success: true\n  teardown:\n    method: "DELETE"\n    endpoint: "/sonicos/resource/name/test_resource"',
        "test_module": "api", "applies_to": "method1", "sort_order": 103,
    },
    {
        "category": "few_shot", "key": "put_resource_by_name_example",
        "title": "PUT by name 端点示例",
        "content": 'put_resource_by_name_example:\n  id: "put_resource_by_name_example"\n  title: "按名称全量更新资源"\n  initial: "防火墙正常运行"\n  steps:\n    - "执行 setup：POST 创建 test_resource"\n    - "发送 PUT 请求到 /api/sonicos/resource/name/test_resource，body 包含 resource 数组"\n    - "验证响应状态码为 200"\n  result: "资源全量更新成功，status.success 为 true"\n  marks: [regression]\n  method: "PUT"\n  endpoint: "/api/sonicos/resource/name/test_resource"\n  payload:\n    resource:\n      - name: "test_resource"\n        comment: "updated"\n  expected_status: 200\n  expected_fields:\n    status.success: true\n  setup:\n    method: "POST"\n    endpoint: "/api/sonicos/resource"\n    payload:\n      resource:\n        - name: "test_resource"\n          comment: "auto test"\n  teardown:\n    method: "DELETE"\n    endpoint: "/sonicos/resource/name/test_resource"',
        "test_module": "api", "applies_to": "method1", "sort_order": 104,
    },
    {
        "category": "few_shot", "key": "put_collection_example",
        "title": "PUT collection 端点示例",
        "content": 'put_collection_example:\n  id: "put_collection_example"\n  title: "全量更新资源集合（PUT collection）"\n  initial: "防火墙正常运行，内置资源存在"\n  steps:\n    - "发送 PUT 请求到 /api/sonicos/resource，body 包含完整资源数组"\n    - "验证响应状态码为 200"\n  result: "资源集合全量更新成功，status.success 为 true"\n  marks: [regression]\n  method: "PUT"\n  endpoint: "/api/sonicos/resource"\n  payload:\n    resource:\n      - name: "default_item"\n        comment: "collection update"\n  expected_status: 200\n  expected_fields:\n    status.success: true\n  teardown: null',
        "test_module": "api", "applies_to": "method1", "sort_order": 105,
    },
    {
        "category": "few_shot", "key": "patch_resource_by_name_example",
        "title": "PATCH by name 端点示例",
        "content": 'patch_resource_by_name_example:\n  id: "patch_resource_by_name_example"\n  title: "按名称局部更新资源"\n  initial: "防火墙正常运行"\n  steps:\n    - "执行 setup：POST 创建 test_resource"\n    - "发送 PATCH 请求到 /api/sonicos/resource/name/test_resource，body 包含 resource 数组"\n    - "验证响应状态码为 200"\n  result: "资源局部更新成功，status.success 为 true"\n  marks: [regression]\n  method: "PATCH"\n  endpoint: "/api/sonicos/resource/name/test_resource"\n  payload:\n    resource:\n      - name: "test_resource"\n        comment: "patched"\n  expected_status: 200\n  expected_fields:\n    status.success: true\n  setup:\n    method: "POST"\n    endpoint: "/api/sonicos/resource"\n    payload:\n      resource:\n        - name: "test_resource"\n          comment: "auto test"\n  teardown:\n    method: "DELETE"\n    endpoint: "/sonicos/resource/name/test_resource"',
        "test_module": "api", "applies_to": "method1", "sort_order": 106,
    },
    {
        "category": "few_shot", "key": "delete_resource_by_name_example",
        "title": "DELETE by name 端点示例",
        "content": 'delete_resource_by_name_example:\n  id: "delete_resource_by_name_example"\n  title: "按名称删除资源"\n  initial: "防火墙正常运行"\n  steps:\n    - "执行 setup：POST 创建 test_resource"\n    - "发送 DELETE 请求到 /api/sonicos/resource/name/test_resource"\n    - "验证响应状态码为 200"\n  result: "资源删除成功，status.success 为 true"\n  marks: [regression]\n  method: "DELETE"\n  endpoint: "/api/sonicos/resource/name/test_resource"\n  expected_status: 200\n  expected_fields:\n    status.success: true\n  setup:\n    method: "POST"\n    endpoint: "/api/sonicos/resource"\n    payload:\n      resource:\n        - name: "test_resource"\n          comment: "auto test"\n  teardown: null',
        "test_module": "api", "applies_to": "method1", "sort_order": 107,
    },
    {
        "category": "few_shot", "key": "negative_not_found_example",
        "title": "负向：查询不存在资源返回 400 示例",
        "content": 'negative_not_found_example:\n  id: "negative_not_found_example"\n  title: "按名称获取不存在的资源返回 400"\n  initial: "防火墙正常运行，资源 nonexistent 不存在"\n  steps:\n    - "发送 GET 请求到 /api/sonicos/resource/name/nonexistent"\n    - "验证响应状态码为 400（SonicOS 对不存在资源返回 E_NO_MATCH）"\n  result: "服务器返回 400，E_NO_MATCH"\n  marks: [negative, regression]\n  method: "GET"\n  endpoint: "/api/sonicos/resource/name/nonexistent"\n  expected_status: 400\n  teardown: null',
        "test_module": "api", "applies_to": "method1", "sort_order": 108,
    },
    {
        "category": "few_shot", "key": "negative_invalid_payload_example",
        "title": "负向：空 name 返回 400 示例",
        "content": 'negative_invalid_payload_example:\n  id: "negative_invalid_payload_example"\n  title: "创建资源时空 name 返回 400"\n  initial: "防火墙正常运行"\n  steps:\n    - "发送 POST 请求到 /api/sonicos/resource，body 中 name 为空字符串"\n    - "验证响应状态码为 400"\n  result: "服务器拒绝请求，返回 400（E_SYNTAX schema validation error）"\n  marks: [negative, regression]\n  method: "POST"\n  endpoint: "/api/sonicos/resource"\n  payload:\n    resource:\n      - name: ""\n  expected_status: 400\n  teardown: null',
        "test_module": "api", "applies_to": "method1", "sort_order": 109,
    },
]


async def _lookup_endpoints_for_prompt(db: AsyncSession, user_message: str) -> str:
    """
    Extract endpoint path hints from the user message, query firewall_endpoints,
    and return a formatted prompt section with all matching endpoints.

    Matching strategy:
    1. Extract explicit paths like PUT /sonicos/... or /api/sonicos/...
    2. Extract module keywords (interfaces, zones, access_rules, etc.)
    3. Find all endpoints for those modules from firewall_endpoints
    """
    import re as _re
    from app.models.firewall_api import FirewallEndpoint

    # Step 1 — extract explicit endpoint paths mentioned in the message
    # Matches: "PUT /sonicos/interfaces/ipv4/name/X4" or "/api/sonicos/zones" or "PUT /api/sonicos/..."
    path_patterns = _re.findall(
        r'(?:(?:GET|POST|PUT|DELETE|PATCH)\s+)?(/(?:api/)?sonicos/[^\s\]>）),]+)',
        user_message,
        _re.IGNORECASE,
    )
    # Also match bare paths after Chinese colons like "接口路径: PUT /sonicos/..."
    method_path_patterns = _re.findall(
        r'\b(GET|POST|PUT|DELETE|PATCH)\s+(/(?:api/)?sonicos/[^\s\]>）),]+)',
        user_message,
        _re.IGNORECASE,
    )

    # Normalise: strip trailing /name/X4 style concrete values to get the template path segments
    # e.g. /sonicos/interfaces/ipv4/name/X4 → /interfaces/ipv4 (module part)
    modules_to_search = set()
    explicit_methods: dict[str, str] = {}  # path -> method

    for method, path in method_path_patterns:
        # normalise to /api/sonicos/... form
        norm = path if path.startswith("/api/") else "/api" + path
        explicit_methods[norm.rstrip("/")] = method.upper()

    all_paths = path_patterns + [p for _, p in method_path_patterns]
    for raw_path in all_paths:
        norm = raw_path if raw_path.startswith("/api/") else "/api" + raw_path
        # extract module: /api/sonicos/<module>/...
        parts = norm.strip("/").split("/")
        # parts = ['api', 'sonicos', 'module', ...]
        if len(parts) >= 3:
            modules_to_search.add(parts[2])  # e.g. 'interfaces', 'zones'

    # Step 2 — also extract module keywords from natural language
    # Common SonicOS module names
    _KNOWN_MODULES = [
        "interfaces", "zones", "access_rules", "nat_policies", "address_objects",
        "address_groups", "service_objects", "service_groups", "users", "routing",
        "vpn", "dhcp", "dns", "firewall", "security_policies", "qos", "ssl",
        "content_filter", "app_rules", "bandwidth", "decryption",
    ]
    msg_lower = user_message.lower()
    for mod in _KNOWN_MODULES:
        # also check common Chinese aliases
        if mod in msg_lower:
            modules_to_search.add(mod)

    if not modules_to_search and not explicit_methods:
        return ""

    # Step 3 — query DB for matching endpoints
    conditions = []
    for mod in modules_to_search:
        conditions.append(FirewallEndpoint.endpoint.ilike(f"/api/sonicos/{mod}%"))
    for path in explicit_methods:
        conditions.append(FirewallEndpoint.endpoint.ilike(f"{path}%"))

    if not conditions:
        return ""

    from sqlalchemy import or_
    q = (
        select(FirewallEndpoint)
        .where(FirewallEndpoint.is_active == True, or_(*conditions))  # noqa: E712
        .order_by(FirewallEndpoint.endpoint, FirewallEndpoint.method)
        .limit(40)
    )
    result = await db.execute(q)
    endpoints = result.scalars().all()

    if not endpoints:
        return ""

    return _format_endpoints_for_prompt(endpoints)


def _format_endpoints_for_prompt(endpoints: list) -> str:
    """Format firewall endpoint records into a prompt section for the AI."""
    if not endpoints:
        return ""
    lines = ["## 端点库参考数据（来自 firewall_endpoints）\n",
             "以下是从端点库中找到的匹配端点，请根据这些端点的 method、path 生成测试用例，",
             "无需向用户询问请求方法、请求参数或预期状态码：\n"]
    current_group = None
    for ep in endpoints:
        # group by base path (strip /name/{NAME} etc.)
        parts = ep.endpoint.split("/")
        # base = first 4 segments: /api/sonicos/<module>[/<sub>]
        base = "/".join(parts[:5]) if len(parts) >= 5 else ep.endpoint
        if base != current_group:
            current_group = base
            lines.append(f"\n**资源路径组: {base}**")

        req_body = ""
        if ep.request_body and ep.request_body != "null":
            import json as _json
            try:
                req_body = f"  request_body: {_json.dumps(ep.request_body, ensure_ascii=False)}"
            except Exception:
                pass
        resp_body = ""
        if ep.response_body and ep.response_body != "null":
            import json as _json
            try:
                resp_body = f"  response_body: {_json.dumps(ep.response_body, ensure_ascii=False)[:200]}"
            except Exception:
                pass
        status = f"  expected_status: {ep.status_code}" if ep.status_code else ""
        lines.append(f"- {ep.method:6} {ep.endpoint}{status}{req_body}{resp_body}")

    lines.append("\n")
    return "\n".join(lines)


async def _load_knowledge(db: AsyncSession, test_module: str = "api", applies_to: str | None = None) -> list:
    """Load active knowledge entries for the given module, ordered by sort_order."""
    q = select(KnowledgeEntry).where(
        KnowledgeEntry.test_module == test_module,
        KnowledgeEntry.is_active == True,  # noqa: E712
    )
    if applies_to:
        q = q.where(KnowledgeEntry.applies_to.in_([applies_to, "both"]))
    q = q.order_by(KnowledgeEntry.sort_order, KnowledgeEntry.id)
    result = await db.execute(q)
    return result.scalars().all()


def _format_knowledge_for_prompt(entries: list) -> str:
    """Format knowledge entries into a prompt section."""
    if not entries:
        return ""
    lines = ["## 知识库（SonicOS API 规则）\n"]
    for e in entries:
        lines.append(f"### {e.title}\n{e.content}\n")
    return "\n".join(lines)


@router.get("/automation/knowledge", response_model=list[KnowledgeEntryRead])
async def list_knowledge(
    test_module: str = Query("api"),
    applies_to: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    include_inactive: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = select(KnowledgeEntry).where(KnowledgeEntry.test_module == test_module)
    if not include_inactive:
        q = q.where(KnowledgeEntry.is_active == True)  # noqa: E712
    if applies_to:
        q = q.where(KnowledgeEntry.applies_to == applies_to)
    if category:
        q = q.where(KnowledgeEntry.category == category)
    q = q.order_by(KnowledgeEntry.sort_order, KnowledgeEntry.id)
    result = await db.execute(q)
    return result.scalars().all()


@router.post("/automation/knowledge", response_model=KnowledgeEntryRead, status_code=201)
async def create_knowledge(
    body: KnowledgeEntryCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    entry = KnowledgeEntry(**body.model_dump())
    db.add(entry)
    await db.commit()
    await db.refresh(entry)
    return entry


@router.patch("/automation/knowledge/{entry_id}", response_model=KnowledgeEntryRead)
async def patch_knowledge(
    entry_id: int,
    body: KnowledgeEntryPatch,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    entry = await db.get(KnowledgeEntry, entry_id)
    if not entry:
        raise HTTPException(404, "Knowledge entry not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(entry, k, v)
    await db.commit()
    await db.refresh(entry)
    return entry


@router.delete("/automation/knowledge/{entry_id}", status_code=204)
async def delete_knowledge(
    entry_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    entry = await db.get(KnowledgeEntry, entry_id)
    if not entry:
        raise HTTPException(404, "Knowledge entry not found")
    await db.delete(entry)
    await db.commit()


@router.post("/automation/knowledge/reset", response_model=list[KnowledgeEntryRead])
async def reset_knowledge(
    test_module: str = Query("api"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete all entries for the module and re-seed with built-in defaults."""
    await db.execute(
        delete(KnowledgeEntry).where(KnowledgeEntry.test_module == test_module)
    )
    seeds = [e for e in _DEFAULT_KNOWLEDGE_SEED if e["test_module"] == test_module]
    entries = [KnowledgeEntry(**s) for s in seeds]
    for e in entries:
        db.add(e)
    await db.commit()
    result = await db.execute(
        select(KnowledgeEntry).where(KnowledgeEntry.test_module == test_module)
        .order_by(KnowledgeEntry.sort_order)
    )
    return result.scalars().all()


# ═══════════════════════════════════════════════════════════════════════
# Framework sync + RAG index management
# ═══════════════════════════════════════════════════════════════════════

@router.get("/automation/framework/status")
async def framework_status(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return the current framework snapshot + last sync record."""
    from app.services.framework_sync_service import get_latest_sync
    from app.core.framework_source import get_default_source
    snap = get_default_source().checkout()
    last = await get_latest_sync(db)
    return {
        "snapshot": {"path": snap.path, "commit": snap.commit,
                      "version": snap.version, "file_count": snap.file_count},
        "last_sync": ({
            "commit_hash": last.commit_hash,
            "status": last.status,
            "rag_indexed": last.rag_indexed,
            "synced_at": last.synced_at.isoformat() if last else None,
            "message": last.message,
        } if last else None),
    }


@router.post("/automation/framework/rebuild")
async def framework_rebuild(
    force: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Checkout framework + rebuild RAG index. force=True ignores drift check."""
    from app.services.framework_sync_service import sync_and_index
    return await sync_and_index(db, force=force)


# ═══════════════════════════════════════════════════════════════════════
# Generated suite management (draft → validate → sync → run)
# ═══════════════════════════════════════════════════════════════════════

@router.get("/automation/suites")
async def list_suites(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List suites owned by the current user."""
    from app.services.suite_service import list_user_suites
    return await list_user_suites(db, current_user.id)


@router.get("/automation/suites/{suite_id}")
async def get_suite_endpoint(
    suite_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from app.services.suite_service import get_suite as _get
    s = await _get(db, suite_id, current_user.id)
    if not s:
        raise HTTPException(404, "Suite not found")
    return s


@router.get("/automation/suites/{suite_id}/versions")
async def list_suite_versions(
    suite_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Version history for the suite (metadata only, no file bodies)."""
    from app.services.suite_service import get_suite as _get
    from app.models.automation import GeneratedSuiteVersion
    s = await _get(db, suite_id, current_user.id)
    if not s:
        raise HTTPException(404, "Suite not found")
    rows = (await db.execute(
        select(GeneratedSuiteVersion)
        .where(GeneratedSuiteVersion.suite_id == suite_id)
        .order_by(GeneratedSuiteVersion.version.desc())
    )).scalars().all()
    return [{
        "id": v.id,
        "version": v.version,
        "change_note": v.change_note,
        "file_count": len(v.files or []),
        "created_at": v.created_at.isoformat() if v.created_at else None,
    } for v in rows]


@router.post("/automation/suites/{suite_id}/validate")
async def validate_suite_endpoint(
    suite_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Static-only validation (YAML schema + Python AST). No firewall calls."""
    from app.services.suite_service import get_suite as _get, validate_suite as _validate
    s = await _get(db, suite_id, current_user.id)
    if not s:
        raise HTTPException(404, "Suite not found")
    result = _validate(s)
    s.validation_result = result
    s.status = "validated" if result["valid"] else "draft"
    await db.commit()
    return result


@router.patch("/automation/suites/{suite_id}")
async def edit_suite(
    suite_id: int,
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Edit suite files (creates a new version)."""
    from app.services.suite_service import get_suite as _get, update_suite_files
    s = await _get(db, suite_id, current_user.id)
    if not s:
        raise HTTPException(404, "Suite not found")
    files = body.get("files")
    if files is None:
        raise HTTPException(400, "files field is required")
    return await update_suite_files(
        db, s, files=files, manifest=body.get("manifest"),
        change_note=body.get("change_note", "manual edit"), user_id=current_user.id,
    )


@router.post("/automation/suites/{suite_id}/rollback")
async def rollback_suite(
    suite_id: int,
    version: int = Query(..., ge=1),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Rollback suite files to a previous version."""
    from app.services.suite_service import get_suite as _get, rollback_suite as _rb
    s = await _get(db, suite_id, current_user.id)
    if not s:
        raise HTTPException(404, "Suite not found")
    return await _rb(db, s, version=version, user_id=current_user.id)


@router.post("/automation/suites/{suite_id}/sync")
async def sync_suite(
    suite_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Push suite files to Worker (user-isolated dir). Local never runs tests."""
    from app.services.suite_service import get_suite as _get, sync_to_worker
    s = await _get(db, suite_id, current_user.id)
    if not s:
        raise HTTPException(404, "Suite not found")
    try:
        result = await sync_to_worker(s, current_user.id)
        await db.commit()
        return result
    except Exception as e:
        raise HTTPException(502, f"Worker sync failed: {e}")


@router.post("/automation/suites/{suite_id}/run")
async def run_suite(
    suite_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Run the suite's pytest on the Worker and return raw output."""
    from app.services.suite_service import get_suite as _get, run_on_worker
    s = await _get(db, suite_id, current_user.id)
    if not s:
        raise HTTPException(404, "Suite not found")
    if s.status not in ("synced", "running", "passed", "failed"):
        raise HTTPException(400, "Suite must be synced before running")
    s.status = "running"
    await db.commit()
    try:
        result = await run_on_worker(s)
        s.status = "passed" if result["exit_code"] == 0 else "failed"
        await db.commit()
        return result
    except Exception as e:
        s.status = "failed"
        await db.commit()
        raise HTTPException(502, f"Worker run failed: {e}")


# ═══════════════════════════════════════════════════════════════════════
# Phase 2 - Agent-based suite generation (LangChain + RAG + MCP tools)
# Structured output -> GeneratedSuite draft. Local never executes tests.
# ═══════════════════════════════════════════════════════════════════════

@router.post("/automation/conversations/{conv_id}/messages/v2")
async def send_message_v2(
    conv_id: int,
    body: MessageCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Agent generation over SSE with keepalive. Events are JSON lines.

    Events: phase | classified | tool_call | validation | clarify |
            warning | error | done (files + manifest + suite_id).
    """
    conv = await db.get(Conversation, conv_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")

    user_msg = Message(conversation_id=conv_id, role="user", content=body.content)
    db.add(user_msg)
    await db.commit()

    hist = (await db.execute(
        select(Message).where(Message.conversation_id == conv_id).order_by(Message.created_at)
    )).scalars().all()
    history = [{"role": m.role, "content": m.content or ""} for m in hist]

    hint = None
    if body.context_hint and body.context_hint.startswith("GENERATE:"):
        hint = body.context_hint.split(":", 1)[1].strip().lower()

    async def _stream():
        import json as _json
        import asyncio as _aio
        from app.core.suite_agent import run_generation_events
        from app.services.suite_service import create_suite

        queue: _aio.Queue = _aio.Queue()
        SENTINEL = {"__end__": True}

        def _sse(ev: dict) -> str:
            return f"data: {_json.dumps(ev, ensure_ascii=False)}\n\n"

        async def _produce():
            try:
                async for ev in run_generation_events(db, body.content or "", history, hint):
                    kind = ev.get("event")
                    if kind == "clarify":
                        ai_msg = Message(conversation_id=conv_id, role="assistant",
                                         content=ev.get("question", ""), model_used="agent-v2")
                        db.add(ai_msg)
                        await db.commit()
                        await queue.put(ev)
                    elif kind == "done":
                        suite = await create_suite(
                            db,
                            user_id=current_user.id,
                            name=(ev.get("summary") or f"{ev.get('module','suite')} 测试套件")[:120],
                            files=ev["files"],
                            manifest=ev.get("manifest"),
                            test_type=ev.get("test_type", "api"),
                            conversation_id=conv_id,
                            framework_commit=ev.get("framework_commit"),
                            description=ev.get("summary"),
                        )
                        ai_msg = Message(
                            conversation_id=conv_id, role="assistant",
                            content=ev.get("summary", ""),
                            code=_json.dumps(ev["files"], ensure_ascii=False),
                            code_language=ev.get("test_type", "api"),
                            model_used="agent-v2",
                            meta={"suite_id": suite.id, "valid": ev.get("valid"),
                                  "framework_commit": ev.get("framework_commit")},
                        )
                        db.add(ai_msg)
                        await db.commit()
                        await queue.put({**ev, "suite_id": suite.id, "status": suite.status})
                    else:
                        await queue.put(ev)
            except Exception as e:
                logger.exception("suite generation stream failed (conv=%s, user=%s)",
                                 conv_id, current_user.id)
                await queue.put({"event": "error", "stage": "stream", "message": str(e)[:500]})
            finally:
                await queue.put(SENTINEL)

        async def _heartbeat():
            # SSE comment every 15s keeps proxies (nginx 600s idle) from cutting
            # the connection during long research/generate calls.
            while True:
                await _aio.sleep(15)
                await queue.put({"__ping__": True})

        producer = _aio.create_task(_produce())
        beat = _aio.create_task(_heartbeat())
        try:
            while True:
                item = await queue.get()
                if item.get("__end__"):
                    break
                if item.get("__ping__"):
                    yield ": ping\n\n"
                else:
                    yield _sse(item)
        finally:
            beat.cancel()
            producer.cancel()
        yield "data: [DONE]\n\n"

    return StreamingResponse(_stream(), media_type="text/event-stream")
