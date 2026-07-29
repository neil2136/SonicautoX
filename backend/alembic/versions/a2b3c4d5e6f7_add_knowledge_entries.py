"""add_knowledge_entries

Revision ID: a2b3c4d5e6f7
Revises: f1a2b3c4d5e6
Create Date: 2026-07-27 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'a2b3c4d5e6f7'
down_revision: Union[str, Sequence[str], None] = 'd2e3f4a5b6c7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'knowledge_entries',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('category', sa.String(50), nullable=False),
        sa.Column('key', sa.String(100), nullable=False),
        sa.Column('title', sa.String(500), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('test_module', sa.String(20), nullable=False, server_default='api'),
        sa.Column('applies_to', sa.String(20), nullable=False, server_default='both'),
        sa.Column('is_active', sa.Boolean(), nullable=True, server_default='true'),
        sa.Column('sort_order', sa.Integer(), nullable=True, server_default='0'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), onupdate=sa.func.now()),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('key'),
    )
    op.create_index('ix_knowledge_entries_id', 'knowledge_entries', ['id'])

    # Seed initial SonicOS API knowledge (API module, applies_to both methods)
    op.execute("""
        INSERT INTO knowledge_entries (category, key, title, content, test_module, applies_to, is_active, sort_order) VALUES
        ('sonicos_rules', 'payload_wrapping',
         'POST/PUT/PATCH payload 必须使用资源数组包装',
         'SonicOS REST API 的 POST/PUT/PATCH payload 格式统一为：{ "<resource_key>": [ { <resource_fields> } ] }，例如 zones 的 POST payload：{"zones": [{"name": "test_zone", "security_type": "trusted"}]}。禁止使用扁平结构 {"name": "...", "comment": "..."}。',
         'api', 'both', true, 1),

        ('sonicos_rules', 'error_400_not_404',
         '不存在资源返回 400（E_NO_MATCH），不是 404',
         'SonicOS 对按 name/uuid 查询不存在的资源，返回 HTTP 400（错误码 E_NO_MATCH），而非 404。所有"查询不存在资源"的负向用例 expected_status 应为 400，不是 404。',
         'api', 'both', true, 2),

        ('sonicos_rules', 'real_resource_names',
         'GET by name/uuid 必须使用真实存在的内置资源名',
         '带路径参数的 GET 正向用例（如 /name/{NAME}）必须使用真实存在的内置资源名称（如系统默认区域 LAN、WAN、DMZ 等），不得使用虚构的 "abc123"、"test_zone"（这类在防火墙上不存在，GET 会返回 400）。',
         'api', 'both', true, 3),

        ('sonicos_rules', 'reporting_bare_list',
         'reporting/* 端点响应为裸 list，无 status 包装',
         '/api/sonicos/reporting/* 端点响应体是裸数组（list），没有 {"status": ...} 包装。reporting 端点的用例不能有 expected_fields.status.success（会 KeyError）。reporting/name/{NAME} 有时忽略路径参数返回全量 list（HTTP 200），expected_status 应为 200。',
         'api', 'both', true, 4),

        ('sonicos_rules', 'required_fields',
         'POST payload 中 name 为空字符串返回 400；必填字段不可省略',
         '负向测试时，发送 name 为空字符串的 payload 应使用资源数组包装，expected_status 为 400。许多资源有类型字段（如 zones 的 security_type），POST 时若省略必填字段，SonicOS 返回 HTTP 500（E_ERROR），setup 和 POST 正向用例的 payload 必须包含资源的必填字段。',
         'api', 'both', true, 5),

        ('sonicos_rules', 'teardown_endpoint_format',
         'teardown.endpoint 以 /sonicos/ 开头（去掉 /api 前缀）',
         'teardown.endpoint 使用 /sonicos/ 开头（去掉 /api 前缀），例如：teardown: {method: DELETE, endpoint: "/sonicos/zones/name/test_zone"}。setup.endpoint 使用 /api/sonicos/ 开头。',
         'api', 'both', true, 6),

        ('sonicos_rules', 'post_pending_config',
         '每次 PUT/POST/DELETE 后必须调用 post_pending_config() 提交变更',
         '在 Python pytest 代码中，每次 PUT/POST/DELETE 修改防火墙配置后，必须立即调用 sonicos_api.post_pending_config() 提交变更。没有此调用则变更是 staged 状态，GET 验证步骤会读取旧配置。',
         'api', 'method2', true, 7),

        ('sonicos_rules', 'setup_teardown_rules',
         'setup 和 teardown 使用规则',
         'setup 用于在执行本用例前先创建被操作的资源。必须写 setup 的场景：DELETE 端点（需要先有资源才能删除）；PUT/PATCH 端点路径包含 /name/ 或 /uuid/（操作具名资源，需先创建）。不需要 setup 的场景：GET 端点（只读）、POST 创建端点（自身就是创建）、PUT/PATCH 集合端点（路径不含 /name/ /uuid/）、负向用例。teardown 规则：POST 创建用例必须有 teardown（DELETE 对应资源）；DELETE 用例 teardown 为 null；GET 用例 teardown 为 null。',
         'api', 'both', true, 8)
    """)


def downgrade() -> None:
    op.drop_index('ix_knowledge_entries_id', table_name='knowledge_entries')
    op.drop_table('knowledge_entries')
