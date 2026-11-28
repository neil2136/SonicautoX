"""phase9_rag_suites — GeneratedSuite + versioning + FrameworkSync

Revision ID: d4e5f6a7b8c9
Revises: c564b54afc1b
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "d4e5f6a7b8c9"
down_revision: Union[str, Sequence[str], None] = "c564b54afc1b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "framework_syncs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(20), server_default="local"),
        sa.Column("branch", sa.String(100), server_default="main"),
        sa.Column("commit_hash", sa.String(64), nullable=False),
        sa.Column("file_count", sa.Integer(), server_default="0"),
        sa.Column("rag_indexed", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("status", sa.String(20), server_default="success"),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("synced_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "generated_suites",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("conversation_id", sa.Integer(), sa.ForeignKey("conversations.id"), nullable=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("test_type", sa.String(20), nullable=False, server_default="api"),
        sa.Column("files", sa.JSON(), nullable=False),
        sa.Column("manifest", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(20), server_default="draft"),
        sa.Column("validation_result", sa.JSON(), nullable=True),
        sa.Column("framework_commit", sa.String(64), nullable=True),
        sa.Column("worker_path", sa.String(500), nullable=True),
        sa.Column("current_version", sa.Integer(), server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_generated_suites_user_id", "generated_suites", ["user_id"])

    op.create_table(
        "generated_suite_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("suite_id", sa.Integer(), sa.ForeignKey("generated_suites.id"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("files", sa.JSON(), nullable=False),
        sa.Column("manifest", sa.JSON(), nullable=True),
        sa.Column("change_note", sa.String(500), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("suite_id", "version", name="uq_suite_version"),
    )
    op.create_index("ix_generated_suite_versions_suite_id", "generated_suite_versions", ["suite_id"])


def downgrade() -> None:
    op.drop_table("generated_suite_versions")
    op.drop_table("generated_suites")
    op.drop_table("framework_syncs")
