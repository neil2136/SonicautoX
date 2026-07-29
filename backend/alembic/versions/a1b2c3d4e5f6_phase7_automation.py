"""phase7_automation

Revision ID: a1b2c3d4e5f6
Revises: 2e9ae9ec430f
Create Date: 2026-06-30 12:00:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, None] = "2e9ae9ec430f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # schedules (referenced by scripts)
    op.create_table(
        "schedules",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(200), nullable=True),
        sa.Column("cron_expression", sa.String(100), nullable=True),
        sa.Column("is_active", sa.Boolean(), default=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("meta", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )

    # conversations
    op.create_table(
        "conversations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(500), nullable=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("testbed_id", sa.Integer(), sa.ForeignKey("testbeds.id"), nullable=True),
        sa.Column("product_id", sa.Integer(), nullable=True),
        sa.Column("context", sa.JSON(), nullable=True),
        sa.Column("is_shared", sa.Boolean(), default=False),
        sa.Column("share_token", sa.String(64), nullable=True, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_conversations_share_token", "conversations", ["share_token"], unique=True)

    # messages
    op.create_table(
        "messages",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("conversation_id", sa.Integer(), sa.ForeignKey("conversations.id"), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("code", sa.Text(), nullable=True),
        sa.Column("code_language", sa.String(50), nullable=True),
        sa.Column("tokens_used", sa.Integer(), nullable=True),
        sa.Column("model_used", sa.String(100), nullable=True),
        sa.Column("meta", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
    )

    # products
    op.create_table(
        "products",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("capabilities", sa.JSON(), nullable=True),
        sa.Column("meta", sa.JSON(), nullable=True),
        sa.Column("is_active", sa.Boolean(), default=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )

    # scripts
    op.create_table(
        "scripts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(500), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("script_type", sa.String(50), default="python"),
        sa.Column("language", sa.String(50), nullable=True),
        sa.Column("file_path", sa.String(1000), nullable=True),
        sa.Column("git_path", sa.String(1000), nullable=True),
        sa.Column("product_id", sa.Integer(), nullable=True),
        sa.Column("tags", sa.JSON(), nullable=True),
        sa.Column("meta", sa.JSON(), nullable=True),
        sa.Column("schedule_id", sa.Integer(), sa.ForeignKey("schedules.id"), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )

    # script_templates
    op.create_table(
        "script_templates",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(500), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("framework", sa.String(50), nullable=True),
        sa.Column("variables", sa.JSON(), nullable=True),
        sa.Column("is_active", sa.Boolean(), default=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )

    # executions
    op.create_table(
        "executions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("conversation_id", sa.Integer(), sa.ForeignKey("conversations.id"), nullable=True),
        sa.Column("message_id", sa.Integer(), sa.ForeignKey("messages.id"), nullable=True),
        sa.Column("script_id", sa.Integer(), sa.ForeignKey("scripts.id"), nullable=True),
        sa.Column("testbed_id", sa.Integer(), sa.ForeignKey("testbeds.id"), nullable=True),
        sa.Column("worker_id", sa.String(100), nullable=True),
        sa.Column("status", sa.String(50), default="pending"),
        sa.Column("exit_code", sa.Integer(), nullable=True),
        sa.Column("output", sa.Text(), nullable=True),
        sa.Column("error_output", sa.Text(), nullable=True),
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("batch_id", sa.String(100), nullable=True),
        sa.Column("triggered_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_executions_batch_id", "executions", ["batch_id"])

    # step_executions
    op.create_table(
        "step_executions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("execution_id", sa.Integer(), sa.ForeignKey("executions.id"), nullable=False),
        sa.Column("step_name", sa.String(200), nullable=True),
        sa.Column("step_index", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(50), default="pending"),
        sa.Column("output", sa.Text(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )

    # workers
    op.create_table(
        "workers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("worker_id", sa.String(100), nullable=False),
        sa.Column("hostname", sa.String(200), nullable=True),
        sa.Column("ip_address", sa.String(50), nullable=True),
        sa.Column("os_type", sa.String(50), nullable=True),
        sa.Column("supported_frameworks", sa.JSON(), nullable=True),
        sa.Column("network_zone", sa.String(100), nullable=True),
        sa.Column("status", sa.String(50), default="online"),
        sa.Column("drain_mode", sa.Boolean(), default=False),
        sa.Column("last_heartbeat", sa.DateTime(timezone=True), nullable=True),
        sa.Column("meta", sa.JSON(), nullable=True),
        sa.Column("registered_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("worker_id"),
    )
    op.create_index("ix_workers_worker_id", "workers", ["worker_id"], unique=True)

    # suite_issues
    op.create_table(
        "suite_issues",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("execution_id", sa.Integer(), sa.ForeignKey("executions.id"), nullable=True),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("severity", sa.String(50), default="medium"),
        sa.Column("status", sa.String(50), default="open"),
        sa.Column("conversation_id", sa.Integer(), sa.ForeignKey("conversations.id"), nullable=True),
        sa.Column("meta", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )

    # test_data
    op.create_table(
        "test_data",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("category", sa.String(100), nullable=True),
        sa.Column("data", sa.JSON(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("tags", sa.JSON(), nullable=True),
        sa.Column("use_count", sa.Integer(), default=0),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )

    # Seed: default script templates
    op.bulk_insert(
        sa.table(
            "script_templates",
            sa.column("name", sa.String),
            sa.column("framework", sa.String),
            sa.column("description", sa.Text),
            sa.column("content", sa.Text),
            sa.column("is_active", sa.Boolean),
        ),
        [
            {
                "name": "Robot Framework Basic",
                "framework": "robot",
                "description": "Basic Robot Framework test suite template",
                "content": "*** Settings ***\nLibrary    Collections\n\n*** Variables ***\n${HOST}    localhost\n\n*** Test Cases ***\nBasic Test\n    Log    Hello World\n\n*** Keywords ***\nCustom Keyword\n    [Arguments]    ${arg}\n    Log    ${arg}\n",
                "is_active": True,
            },
            {
                "name": "pytest Basic",
                "framework": "pytest",
                "description": "Basic pytest test module template",
                "content": "import pytest\n\n\n@pytest.fixture\ndef setup():\n    yield\n\n\ndef test_basic(setup):\n    assert True\n",
                "is_active": True,
            },
            {
                "name": "Shell Script Basic",
                "framework": "shell",
                "description": "Basic shell test script",
                "content": "#!/bin/bash\nset -e\n\nHOST=${HOST:-localhost}\n\necho \"Testing connection to $HOST\"\nping -c 1 $HOST && echo 'PASS' || echo 'FAIL'\n",
                "is_active": True,
            },
        ],
    )


def downgrade() -> None:
    op.drop_table("test_data")
    op.drop_table("suite_issues")
    op.drop_index("ix_workers_worker_id", "workers")
    op.drop_table("workers")
    op.drop_table("step_executions")
    op.drop_index("ix_executions_batch_id", "executions")
    op.drop_table("executions")
    op.drop_table("script_templates")
    op.drop_table("scripts")
    op.drop_table("products")
    op.drop_table("messages")
    op.drop_index("ix_conversations_share_token", "conversations")
    op.drop_table("conversations")
    op.drop_table("schedules")
