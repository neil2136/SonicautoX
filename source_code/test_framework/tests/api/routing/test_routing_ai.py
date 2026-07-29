import pytest
from tests.api.bin.api_helpers import CRUDBaseTest, load_cases

pytestmark = [
    pytest.mark.api,
    pytest.mark.routing,
    pytest.mark.xdist_group("routing"),
]


class TestRouting(CRUDBaseTest):
    """
    静态路由 API 测试。
    数据来源：tests/api/data/routing/cases.yaml
    """
    FEATURE = "routing"
    RESOURCE_KEY = "routing_policies"
    ITEM_KEY = "ipv4"

    @pytest.mark.parametrize("case", load_cases("routing", "ai_cases.yaml"))
    def test_case(self, case, fw, teardown_registry):
        self.execute_case(fw.routing, case, teardown_registry)
