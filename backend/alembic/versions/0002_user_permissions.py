"""Add user_permissions table and account lockout fields

Revision ID: 0002
Revises: 0001
Create Date: 2026-06-30

"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("failed_login_attempts", sa.Integer(), server_default="0"))
    op.add_column("users", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "user_permissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("hosts", sa.Boolean(), server_default="true"),
        sa.Column("testbeds", sa.Boolean(), server_default="true"),
        sa.Column("nodes", sa.Boolean(), server_default="true"),
        sa.Column("automation", sa.Boolean(), server_default="true"),
        sa.Column("harbor", sa.Boolean(), server_default="true"),
        sa.Column("settings", sa.Boolean(), server_default="false"),
    )
    op.create_index("ix_user_permissions_user_id", "user_permissions", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_user_permissions_user_id", "user_permissions")
    op.drop_table("user_permissions")
    op.drop_column("users", "locked_until")
    op.drop_column("users", "failed_login_attempts")
