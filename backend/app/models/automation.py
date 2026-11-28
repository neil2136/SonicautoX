from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey, JSON, func, Float
from sqlalchemy.orm import relationship
from app.core.database import Base


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(500), nullable=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    testbed_id = Column(Integer, ForeignKey("testbeds.id"), nullable=True)
    product_id = Column(Integer, nullable=True)
    context = Column(JSON, nullable=True)
    is_shared = Column(Boolean, default=False)
    share_token = Column(String(64), nullable=True, unique=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan",
                            order_by="Message.created_at")
    executions = relationship("Execution", back_populates="conversation")


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=False)
    role = Column(String(20), nullable=False)  # user/assistant/system
    content = Column(Text, nullable=True)
    code = Column(Text, nullable=True)
    code_language = Column(String(50), nullable=True)
    tokens_used = Column(Integer, nullable=True)
    model_used = Column(String(100), nullable=True)
    meta = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    conversation = relationship("Conversation", back_populates="messages")
    executions = relationship("Execution", back_populates="message")


class Script(Base):
    __tablename__ = "scripts"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    content = Column(Text, nullable=True)
    script_type = Column(String(50), default="python")  # python/robot/shell/ansible
    language = Column(String(50), nullable=True)
    file_path = Column(String(1000), nullable=True)
    git_path = Column(String(1000), nullable=True)
    product_id = Column(Integer, nullable=True)
    tags = Column(JSON, nullable=True)
    meta = Column(JSON, nullable=True)
    schedule_id = Column(Integer, ForeignKey("schedules.id"), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    executions = relationship("Execution", back_populates="script")


class ScriptTemplate(Base):
    __tablename__ = "script_templates"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    content = Column(Text, nullable=True)
    framework = Column(String(50), nullable=True)  # robot/pytest/unittest
    variables = Column(JSON, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False, unique=True)
    description = Column(Text, nullable=True)
    capabilities = Column(JSON, nullable=True)
    meta = Column(JSON, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class Execution(Base):
    __tablename__ = "executions"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=True)
    message_id = Column(Integer, ForeignKey("messages.id"), nullable=True)
    script_id = Column(Integer, ForeignKey("scripts.id"), nullable=True)
    testbed_id = Column(Integer, ForeignKey("testbeds.id"), nullable=True)
    worker_id = Column(String(100), nullable=True)
    status = Column(String(50), default="pending")  # pending/running/success/failed/cancelled
    exit_code = Column(Integer, nullable=True)
    output = Column(Text, nullable=True)
    error_output = Column(Text, nullable=True)
    duration_seconds = Column(Float, nullable=True)
    batch_id = Column(String(100), nullable=True, index=True)
    triggered_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    conversation = relationship("Conversation", back_populates="executions")
    message = relationship("Message", back_populates="executions")
    script = relationship("Script", back_populates="executions")
    step_executions = relationship("StepExecution", back_populates="execution")


class StepExecution(Base):
    __tablename__ = "step_executions"

    id = Column(Integer, primary_key=True, index=True)
    execution_id = Column(Integer, ForeignKey("executions.id"), nullable=False)
    step_name = Column(String(200), nullable=True)
    step_index = Column(Integer, nullable=True)
    status = Column(String(50), default="pending")
    output = Column(Text, nullable=True)
    error = Column(Text, nullable=True)
    duration_seconds = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    finished_at = Column(DateTime(timezone=True), nullable=True)

    execution = relationship("Execution", back_populates="step_executions")


class Worker(Base):
    __tablename__ = "workers"

    id = Column(Integer, primary_key=True, index=True)
    worker_id = Column(String(100), nullable=False, unique=True, index=True)
    hostname = Column(String(200), nullable=True)
    ip_address = Column(String(50), nullable=True)
    os_type = Column(String(50), nullable=True)  # ubuntu/centos/windows
    supported_frameworks = Column(JSON, nullable=True)  # ["robot","pytest"]
    network_zone = Column(String(100), nullable=True)
    status = Column(String(50), default="online")  # online/offline/draining
    drain_mode = Column(Boolean, default=False)
    last_heartbeat = Column(DateTime(timezone=True), nullable=True)
    meta = Column(JSON, nullable=True)
    registered_at = Column(DateTime(timezone=True), server_default=func.now())


class SuiteIssue(Base):
    __tablename__ = "suite_issues"

    id = Column(Integer, primary_key=True, index=True)
    execution_id = Column(Integer, ForeignKey("executions.id"), nullable=True)
    title = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    severity = Column(String(50), default="medium")  # low/medium/high/critical
    status = Column(String(50), default="open")  # open/dismissed/resolved
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=True)
    meta = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class Schedule(Base):
    __tablename__ = "schedules"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=True)
    cron_expression = Column(String(100), nullable=True)
    is_active = Column(Boolean, default=True)
    last_run_at = Column(DateTime(timezone=True), nullable=True)
    next_run_at = Column(DateTime(timezone=True), nullable=True)
    meta = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    scripts = relationship("Script", foreign_keys="Script.schedule_id")


class TestData(Base):
    __tablename__ = "test_data"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    category = Column(String(100), nullable=True)
    data = Column(JSON, nullable=True)
    description = Column(Text, nullable=True)
    tags = Column(JSON, nullable=True)
    use_count = Column(Integer, default=0)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class AutomationScript(Base):
    """Legacy model — kept for backward compat with existing tasks."""
    __tablename__ = "automation_scripts"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    content = Column(Text, nullable=False)
    script_type = Column(String(50), default="python")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    tasks = relationship("AutomationTask", back_populates="script")


class AutomationTask(Base):
    """Legacy model."""
    __tablename__ = "automation_tasks"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    script_id = Column(Integer, ForeignKey("automation_scripts.id"), nullable=True)
    target_nodes = Column(JSON, nullable=True)
    parameters = Column(JSON, nullable=True)
    status = Column(String(50), default="pending")
    result = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    script = relationship("AutomationScript", back_populates="tasks")


class AIConversation(Base):
    """Legacy model."""
    __tablename__ = "ai_conversations"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(100), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    messages = Column(JSON, default=list)
    token_usage = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class KnowledgeEntry(Base):
    """Shared AI knowledge base for case generation (API / CLI / UI / Functional)."""
    __tablename__ = "knowledge_entries"

    id = Column(Integer, primary_key=True, index=True)
    category = Column(String(50), nullable=False)   # "sonicos_rules"|"yaml_format"|"few_shot"|"custom"
    key = Column(String(100), nullable=False, unique=True)  # slug e.g. "payload_wrapping"
    title = Column(String(500), nullable=False)
    content = Column(Text, nullable=False)
    test_module = Column(String(20), nullable=False, default="api")  # "api"|"cli"|"ui"|"functional"
    applies_to = Column(String(20), nullable=False, default="both")  # "both"|"method1"|"method2"
    is_active = Column(Boolean, default=True)
    sort_order = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class GeneratedSuite(Base):
    """AI-generated test suite, stored as draft before user syncs to Worker.

    Lifecycle: draft → validated → synced → running → passed|failed
    Execution only ever happens on the Worker; this table holds the source
    of truth for the generated files (isolated per user).
    """
    __tablename__ = "generated_suites"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=True)
    name = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    test_type = Column(String(20), nullable=False, default="api")  # api|cli|ui|functional
    files = Column(JSON, nullable=False)          # [{name, language, content}]
    manifest = Column(JSON, nullable=True)
    status = Column(String(20), default="draft")  # draft|validated|synced|running|passed|failed
    validation_result = Column(JSON, nullable=True)
    framework_commit = Column(String(64), nullable=True)   # framework version used at generation
    worker_path = Column(String(500), nullable=True)       # Worker-side path after sync
    current_version = Column(Integer, default=1)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    versions = relationship("GeneratedSuiteVersion", back_populates="suite",
                            cascade="all, delete-orphan", order_by="GeneratedSuiteVersion.version")


class GeneratedSuiteVersion(Base):
    """Immutable snapshot of a suite for rollback / diff.

    Every edit creates a new version row; the suite's current_version
    pointer is advanced. Rollback = copy an old version's files back.
    """
    __tablename__ = "generated_suite_versions"

    id = Column(Integer, primary_key=True, index=True)
    suite_id = Column(Integer, ForeignKey("generated_suites.id"), nullable=False, index=True)
    version = Column(Integer, nullable=False)
    files = Column(JSON, nullable=False)
    manifest = Column(JSON, nullable=True)
    change_note = Column(String(500), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    suite = relationship("GeneratedSuite", back_populates="versions")


class FrameworkSync(Base):
    """Record of each test_framework sync (local fingerprint or GitLab pull).

    Used to decide whether the RAG index needs a rebuild: if the latest
    success row's commit differs from a fresh checkout(), rebuild.
    """
    __tablename__ = "framework_syncs"

    id = Column(Integer, primary_key=True, index=True)
    source = Column(String(20), default="local")   # local|gitlab
    branch = Column(String(100), default="main")
    commit_hash = Column(String(64), nullable=False)
    file_count = Column(Integer, default=0)
    rag_indexed = Column(Boolean, default=False)
    status = Column(String(20), default="success")  # success|failed|indexing
    message = Column(Text, nullable=True)
    synced_at = Column(DateTime(timezone=True), server_default=func.now())
