"""update_container_syntax_schema

Revision ID: c7d8e9f0a1b2
Revises: a1b2c3d4e5f6
Create Date: 2026-07-08 07:15:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "c7d8e9f0a1b2"
down_revision: Union[str, None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("container_syntax", sa.Column("created_by", sa.String(length=100), nullable=True))
    op.drop_column("container_syntax", "description")
    op.drop_column("container_syntax", "example")
    op.drop_column("container_syntax", "category")


def downgrade() -> None:
    op.add_column("container_syntax", sa.Column("category", sa.String(length=100), nullable=True))
    op.add_column("container_syntax", sa.Column("example", sa.Text(), nullable=True))
    op.add_column("container_syntax", sa.Column("description", sa.Text(), nullable=True))
    op.drop_column("container_syntax", "created_by")
