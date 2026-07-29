"""seed_fewshot_entries

Revision ID: b3c4d5e6f7a8
Revises: a2b3c4d5e6f7
Create Date: 2026-07-27 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op

revision: str = 'b3c4d5e6f7a8'
down_revision: Union[str, Sequence[str], None] = 'a2b3c4d5e6f7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Seed the 9 few-shot YAML example entries from _DEFAULT_SHOT in gen_cases.py.
    # category="few_shot", applies_to="method1" (used by Firewall API page generate only).
    # sort_order 101-109 so they appear after the sonicos_rules entries (1-11).
    op.execute(r"""
        INSERT INTO knowledge_entries (category, key, title, content, test_module, applies_to, is_active, sort_order) VALUES

        ('few_shot', 'get_list_example',
         'GET list 端点示例',
         E'get_list_example:\n  id: "get_list_example"\n  title: "获取全部资源列表"\n  initial: "防火墙正常运行"\n  steps:\n    - "发送 GET 请求到 /api/sonicos/resource"\n    - "验证响应状态码为 200"\n  result: "返回资源列表，status.success 为 true"\n  marks: [smoke, parallel_safe]\n  method: "GET"\n  endpoint: "/api/sonicos/resource"\n  expected_status: 200\n  expected_fields:\n    status.success: true',
         'api', 'method1', true, 101),

        ('few_shot', 'get_resource_by_name_example',
         'GET by name 端点示例',
         E'get_resource_by_name_example:\n  id: "get_resource_by_name_example"\n  title: "按名称获取资源"\n  initial: "防火墙正常运行，内置资源 default_item 存在"\n  steps:\n    - "发送 GET 请求到 /api/sonicos/resource/name/default_item"\n    - "验证响应状态码为 200"\n  result: "返回指定资源信息"\n  marks: [regression, parallel_safe]\n  method: "GET"\n  endpoint: "/api/sonicos/resource/name/default_item"\n  expected_status: 200\n  expected_fields:\n    status.success: true',
         'api', 'method1', true, 102),

        ('few_shot', 'create_resource_example',
         'POST 创建资源示例',
         E'create_resource_example:\n  id: "create_resource_example"\n  title: "创建新资源"\n  initial: "防火墙正常运行，test_resource 不存在"\n  steps:\n    - "发送 POST 请求到 /api/sonicos/resource，body 包含 resource 数组和必填字段"\n    - "验证响应状态码为 200"\n  result: "资源创建成功，status.success 为 true"\n  marks: [regression]\n  method: "POST"\n  endpoint: "/api/sonicos/resource"\n  payload:\n    resource:\n      - name: "test_resource"\n        comment: "auto test"\n  expected_status: 200\n  expected_fields:\n    status.success: true\n  teardown:\n    method: "DELETE"\n    endpoint: "/sonicos/resource/name/test_resource"',
         'api', 'method1', true, 103),

        ('few_shot', 'put_resource_by_name_example',
         'PUT by name 端点示例',
         E'put_resource_by_name_example:\n  id: "put_resource_by_name_example"\n  title: "按名称全量更新资源"\n  initial: "防火墙正常运行"\n  steps:\n    - "执行 setup：POST 创建 test_resource"\n    - "发送 PUT 请求到 /api/sonicos/resource/name/test_resource，body 包含 resource 数组"\n    - "验证响应状态码为 200"\n  result: "资源全量更新成功，status.success 为 true"\n  marks: [regression]\n  method: "PUT"\n  endpoint: "/api/sonicos/resource/name/test_resource"\n  payload:\n    resource:\n      - name: "test_resource"\n        comment: "updated"\n  expected_status: 200\n  expected_fields:\n    status.success: true\n  setup:\n    method: "POST"\n    endpoint: "/api/sonicos/resource"\n    payload:\n      resource:\n        - name: "test_resource"\n          comment: "auto test"\n  teardown:\n    method: "DELETE"\n    endpoint: "/sonicos/resource/name/test_resource"',
         'api', 'method1', true, 104),

        ('few_shot', 'put_collection_example',
         'PUT collection 端点示例',
         E'put_collection_example:\n  id: "put_collection_example"\n  title: "全量更新资源集合（PUT collection）"\n  initial: "防火墙正常运行，内置资源存在"\n  steps:\n    - "发送 PUT 请求到 /api/sonicos/resource，body 包含完整资源数组"\n    - "验证响应状态码为 200"\n  result: "资源集合全量更新成功，status.success 为 true"\n  marks: [regression]\n  method: "PUT"\n  endpoint: "/api/sonicos/resource"\n  payload:\n    resource:\n      - name: "default_item"\n        comment: "collection update"\n  expected_status: 200\n  expected_fields:\n    status.success: true\n  teardown: null',
         'api', 'method1', true, 105),

        ('few_shot', 'patch_resource_by_name_example',
         'PATCH by name 端点示例',
         E'patch_resource_by_name_example:\n  id: "patch_resource_by_name_example"\n  title: "按名称局部更新资源"\n  initial: "防火墙正常运行"\n  steps:\n    - "执行 setup：POST 创建 test_resource"\n    - "发送 PATCH 请求到 /api/sonicos/resource/name/test_resource，body 包含 resource 数组"\n    - "验证响应状态码为 200"\n  result: "资源局部更新成功，status.success 为 true"\n  marks: [regression]\n  method: "PATCH"\n  endpoint: "/api/sonicos/resource/name/test_resource"\n  payload:\n    resource:\n      - name: "test_resource"\n        comment: "patched"\n  expected_status: 200\n  expected_fields:\n    status.success: true\n  setup:\n    method: "POST"\n    endpoint: "/api/sonicos/resource"\n    payload:\n      resource:\n        - name: "test_resource"\n          comment: "auto test"\n  teardown:\n    method: "DELETE"\n    endpoint: "/sonicos/resource/name/test_resource"',
         'api', 'method1', true, 106),

        ('few_shot', 'delete_resource_by_name_example',
         'DELETE by name 端点示例',
         E'delete_resource_by_name_example:\n  id: "delete_resource_by_name_example"\n  title: "按名称删除资源"\n  initial: "防火墙正常运行"\n  steps:\n    - "执行 setup：POST 创建 test_resource"\n    - "发送 DELETE 请求到 /api/sonicos/resource/name/test_resource"\n    - "验证响应状态码为 200"\n  result: "资源删除成功，status.success 为 true"\n  marks: [regression]\n  method: "DELETE"\n  endpoint: "/api/sonicos/resource/name/test_resource"\n  expected_status: 200\n  expected_fields:\n    status.success: true\n  setup:\n    method: "POST"\n    endpoint: "/api/sonicos/resource"\n    payload:\n      resource:\n        - name: "test_resource"\n          comment: "auto test"\n  teardown: null',
         'api', 'method1', true, 107),

        ('few_shot', 'negative_not_found_example',
         '负向：查询不存在资源返回 400 示例',
         E'negative_not_found_example:\n  id: "negative_not_found_example"\n  title: "按名称获取不存在的资源返回 400"\n  initial: "防火墙正常运行，资源 nonexistent 不存在"\n  steps:\n    - "发送 GET 请求到 /api/sonicos/resource/name/nonexistent"\n    - "验证响应状态码为 400（SonicOS 对不存在资源返回 E_NO_MATCH）"\n  result: "服务器返回 400，E_NO_MATCH"\n  marks: [negative, regression]\n  method: "GET"\n  endpoint: "/api/sonicos/resource/name/nonexistent"\n  expected_status: 400\n  teardown: null',
         'api', 'method1', true, 108),

        ('few_shot', 'negative_invalid_payload_example',
         '负向：空 name 返回 400 示例',
         E'negative_invalid_payload_example:\n  id: "negative_invalid_payload_example"\n  title: "创建资源时空 name 返回 400"\n  initial: "防火墙正常运行"\n  steps:\n    - "发送 POST 请求到 /api/sonicos/resource，body 中 name 为空字符串"\n    - "验证响应状态码为 400"\n  result: "服务器拒绝请求，返回 400（E_SYNTAX schema validation error）"\n  marks: [negative, regression]\n  method: "POST"\n  endpoint: "/api/sonicos/resource"\n  payload:\n    resource:\n      - name: ""\n  expected_status: 400\n  teardown: null',
         'api', 'method1', true, 109)
    """)


def downgrade() -> None:
    op.execute("""
        DELETE FROM knowledge_entries WHERE category = 'few_shot' AND test_module = 'api'
    """)
