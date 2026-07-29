"""add platform column to firewall_endpoints, widen endpoint col, fix unique constraint

Revision ID: d2e3f4a5b6c7
Revises: c1d2e3f4a5b6
Create Date: 2026-07-16
"""
from alembic import op
import sqlalchemy as sa

revision = "d2e3f4a5b6c7"
down_revision = "c1d2e3f4a5b6"
branch_labels = None
depends_on = None


def upgrade():
    # Widen endpoint column to 1000 chars (full path with /api/sonicos prefix)
    op.alter_column(
        "firewall_endpoints",
        "endpoint",
        type_=sa.String(1000),
        existing_type=sa.String(500),
        existing_nullable=False,
    )

    # Add platform column with default 'Gen7'
    op.add_column(
        "firewall_endpoints",
        sa.Column("platform", sa.String(50), nullable=False, server_default="Gen7"),
    )

    # Drop old unique constraint (method, endpoint) and replace with (platform, method, endpoint)
    op.drop_constraint("uq_fw_method_endpoint", "firewall_endpoints", type_="unique")
    op.create_unique_constraint(
        "uq_fw_platform_method_endpoint",
        "firewall_endpoints",
        ["platform", "method", "endpoint"],
    )


def downgrade():
    op.drop_constraint("uq_fw_platform_method_endpoint", "firewall_endpoints", type_="unique")
    op.create_unique_constraint(
        "uq_fw_method_endpoint", "firewall_endpoints", ["method", "endpoint"]
    )
    op.drop_column("firewall_endpoints", "platform")
    op.alter_column(
        "firewall_endpoints",
        "endpoint",
        type_=sa.String(500),
        existing_type=sa.String(1000),
        existing_nullable=False,
    )
