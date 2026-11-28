from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator
from typing import Optional, Any
from datetime import datetime


# ── Conversation ──────────────────────────────────────────
class ConversationCreate(BaseModel):
    title: Optional[str] = None
    testbed_id: Optional[int] = None
    product_id: Optional[int] = None
    context: Optional[dict] = None


class ConversationPatch(BaseModel):
    title: Optional[str] = None
    context: Optional[dict] = None


class ConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: Optional[str]
    user_id: Optional[int]
    testbed_id: Optional[int]
    product_id: Optional[int]
    is_shared: bool
    share_token: Optional[str]
    created_at: datetime
    updated_at: Optional[datetime]


# ── Message ───────────────────────────────────────────────
class MessageCreate(BaseModel):
    role: str = "user"
    content: str
    context_hint: Optional[str] = None  # passed to system prompt


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    conversation_id: int
    role: str
    content: Optional[str]
    code: Optional[str]
    code_language: Optional[str]
    tokens_used: Optional[int]
    model_used: Optional[str]
    meta: Optional[dict]
    created_at: datetime


class MessageCodePatch(BaseModel):
    code: str
    code_language: Optional[str] = None


# ── Script ────────────────────────────────────────────────
class ScriptCreate(BaseModel):
    name: str
    description: Optional[str] = None
    content: Optional[str] = None
    script_type: Optional[str] = "python"
    language: Optional[str] = None
    file_path: Optional[str] = None
    product_id: Optional[int] = None
    tags: Optional[list[str]] = None


class ScriptPatch(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    content: Optional[str] = None
    script_type: Optional[str] = None
    tags: Optional[list[str]] = None


class ScriptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: Optional[str]
    content: Optional[str]
    script_type: Optional[str]
    language: Optional[str]
    file_path: Optional[str]
    product_id: Optional[int]
    tags: Optional[list]
    created_at: datetime
    updated_at: Optional[datetime]


class ScriptConvertRequest(BaseModel):
    content: str
    from_framework: str  # robot/pytest/unittest
    to_framework: str


class ScanFolderRequest(BaseModel):
    folder_path: str
    recursive: bool = True


# ── Template ──────────────────────────────────────────────
class TemplateCreate(BaseModel):
    name: str
    description: Optional[str] = None
    content: Optional[str] = None
    framework: Optional[str] = None
    variables: Optional[list[dict]] = None


class TemplateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: Optional[str]
    framework: Optional[str]
    variables: Optional[list]
    is_active: bool
    created_at: datetime


# ── Product ───────────────────────────────────────────────
class ProductCreate(BaseModel):
    name: str
    description: Optional[str] = None
    capabilities: Optional[list[dict]] = None


class ProductPatch(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    capabilities: Optional[list[dict]] = None


class ProductRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: Optional[str]
    capabilities: Optional[list]
    is_active: bool
    created_at: datetime


# ── Execution ─────────────────────────────────────────────
class ExecutionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    conversation_id: Optional[int]
    message_id: Optional[int]
    script_id: Optional[int]
    testbed_id: Optional[int]
    worker_id: Optional[str]
    status: str
    exit_code: Optional[int]
    output: Optional[str]
    error_output: Optional[str]
    duration_seconds: Optional[float]
    batch_id: Optional[str]
    started_at: Optional[datetime]
    finished_at: Optional[datetime]
    created_at: datetime


class RunOnTestbedRequest(BaseModel):
    testbed_id: int
    worker_id: Optional[str] = None
    output_folder: Optional[str] = None


class RunSSHRequest(BaseModel):
    testbed_id: int
    output_folder: Optional[str] = None
    pytest_args: Optional[str] = None


class AutoFixRequest(BaseModel):
    error_context: Optional[str] = None
    max_attempts: int = 3


# ── Worker ────────────────────────────────────────────────
class WorkerRegister(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    # Legacy worker images send "container_name" instead of "worker_id"
    worker_id: str = Field(validation_alias=AliasChoices("worker_id", "container_name"))
    hostname: Optional[str] = None
    ip_address: Optional[str] = None
    os_type: Optional[str] = None
    supported_frameworks: Optional[list[str]] = None
    network_zone: Optional[str] = None
    meta: Optional[dict] = None

    @model_validator(mode="before")
    @classmethod
    def _fold_legacy_fields(cls, data):
        """Legacy worker images also send spawned_by / script_type /
        testbed_id / testbed_type / appliance_id — fold them into meta
        so the information is preserved rather than rejected/dropped."""
        if isinstance(data, dict):
            extra = {
                k: data[k]
                for k in ("spawned_by", "script_type", "testbed_id",
                          "testbed_type", "appliance_id")
                if k in data and data[k] is not None
            }
            if extra:
                meta = {**extra, **(data.get("meta") or {})}
                data = {**data, "meta": meta}
        return data


class WorkerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    worker_id: str
    hostname: Optional[str]
    ip_address: Optional[str]
    os_type: Optional[str]
    supported_frameworks: Optional[list]
    network_zone: Optional[str]
    status: str
    drain_mode: bool
    last_heartbeat: Optional[datetime]
    registered_at: datetime


class WorkerHeartbeat(BaseModel):
    status: Optional[str] = "online"
    meta: Optional[dict] = None


class StepResult(BaseModel):
    status: str
    output: Optional[str] = None
    error: Optional[str] = None
    duration_seconds: Optional[float] = None


# ── SuiteIssue ────────────────────────────────────────────
class SuiteIssuePatch(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    severity: Optional[str] = None
    status: Optional[str] = None


class SuiteIssueRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    execution_id: Optional[int]
    title: str
    description: Optional[str]
    severity: str
    status: str
    conversation_id: Optional[int]
    created_at: datetime
    updated_at: Optional[datetime]


# ── Schedule ──────────────────────────────────────────────
class SchedulePatch(BaseModel):
    cron_expression: Optional[str] = None
    is_active: Optional[bool] = None


class ScheduleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: Optional[str]
    cron_expression: Optional[str]
    is_active: bool
    last_run_at: Optional[datetime]
    next_run_at: Optional[datetime]
    created_at: datetime


# ── TestData ──────────────────────────────────────────────
class TestDataCreate(BaseModel):
    name: str
    category: Optional[str] = None
    data: Optional[Any] = None
    description: Optional[str] = None
    tags: Optional[list[str]] = None


class TestDataPatch(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    data: Optional[Any] = None
    description: Optional[str] = None
    tags: Optional[list[str]] = None


class TestDataRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    category: Optional[str]
    data: Optional[Any]
    description: Optional[str]
    tags: Optional[list]
    use_count: int
    created_at: datetime


# ── Workflow ──────────────────────────────────────────────
class WorkflowGenerateRequest(BaseModel):
    description: str
    product_id: Optional[int] = None
    testbed_id: Optional[int] = None
    framework: Optional[str] = "robot"


class WorkflowMatchContainersRequest(BaseModel):
    requirements: list[str]
    testbed_id: Optional[int] = None


# ── Git ───────────────────────────────────────────────────
class GitCommitRequest(BaseModel):
    message: str
    files: Optional[list[str]] = None
    author: Optional[str] = None


class GitRemoteRequest(BaseModel):
    url: str
    branch: Optional[str] = "main"
    username: Optional[str] = None
    token: Optional[str] = None


# ── Predictions ───────────────────────────────────────────
class PredictionRequest(BaseModel):
    script_id: Optional[int] = None
    context: Optional[dict] = None


# ── Discovery ─────────────────────────────────────────────
class DiscoveryAnalyzeRequest(BaseModel):
    content: str
    script_type: Optional[str] = "python"


class DiscoveryScanRequest(BaseModel):
    folder_path: str
    depth: int = 3


# ── KnowledgeEntry ─────────────────────────────────────────
class KnowledgeEntryCreate(BaseModel):
    category: str
    key: str
    title: str
    content: str
    test_module: str = "api"
    applies_to: str = "both"
    is_active: bool = True
    sort_order: int = 0


class KnowledgeEntryPatch(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None
    category: Optional[str] = None
    test_module: Optional[str] = None
    applies_to: Optional[str] = None
    is_active: Optional[bool] = None
    sort_order: Optional[int] = None


class KnowledgeEntryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    category: str
    key: str
    title: str
    content: str
    test_module: str
    applies_to: str
    is_active: bool
    sort_order: int
    created_at: datetime
    updated_at: Optional[datetime]
