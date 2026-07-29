import pytest
from tests.api.bin.api_helpers import CRUDBaseTest, load_cases

pytestmark = [
    pytest.mark.api,
    pytest.mark.dhcp,
    pytest.mark.xdist_group("dhcp"),
]


class TestDhcp(CRUDBaseTest):
    """
    DHCP 服务器配置 API 测试。
    数据来源：tests/api/data/dhcp/cases.yaml
    """
    FEATURE = "dhcp"
    RESOURCE_KEY = "dhcp_scopes"
    ITEM_KEY = ""

    @pytest.mark.parametrize("case", load_cases("dhcp", "ai_cases.yaml"))
    def test_case(self, case, fw, teardown_registry):
        self.execute_case(fw.dhcp, case, teardown_registry)
