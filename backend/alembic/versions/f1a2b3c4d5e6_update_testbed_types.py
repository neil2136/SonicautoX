"""update_testbed_types

Revision ID: f1a2b3c4d5e6
Revises: a1b2c3d4e5f6
Create Date: 2026-07-02 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'f1a2b3c4d5e6'
down_revision: Union[str, Sequence[str], None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    from sqlalchemy.sql import text
    op.execute(text("DELETE FROM lookups WHERE category = 'testbed_types'"))
    op.execute(text("""
        INSERT INTO lookups (category, value, label, sort_order, is_active) VALUES
        ('testbed_types', 'tz',           'tz',           1, true),
        ('testbed_types', 'nsa',          'nsa',          2, true),
        ('testbed_types', 'web_app',      'web_app',      3, true),
        ('testbed_types', 'vpn_client',   'vpn_client',   4, true),
        ('testbed_types', 'desktop_app',  'desktop_app',  5, true),
        ('testbed_types', 'ssl_appliance','ssl_appliance',6, true)
    """))


def downgrade() -> None:
    from sqlalchemy.sql import text
    op.execute(text("DELETE FROM lookups WHERE category = 'testbed_types'"))
    op.execute(text("""
        INSERT INTO lookups (category, value, label, sort_order, is_active) VALUES
        ('testbed_types', 'tz',       'TZ (Threat Zone)', 1, true),
        ('testbed_types', 'vlan',     'VLAN',             2, true),
        ('testbed_types', 'physical', 'Physical',         3, true),
        ('testbed_types', 'hybrid',   'Hybrid',           4, true)
    """))
