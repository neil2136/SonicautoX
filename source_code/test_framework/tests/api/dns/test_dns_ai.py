import pytest
from tests.api.bin.api_helpers import CRUDBaseTest, load_cases

pytestmark = [
    pytest.mark.api,
    pytest.mark.dns,
    pytest.mark.xdist_group("dns"),
]


class TestDns(CRUDBaseTest):
    """
    DNS 配置 API 测试。
    数据来源：tests/api/data/dns/cases.yaml
    """
    FEATURE = "dns"
    RESOURCE_KEY = "dns"
    ITEM_KEY = ""

    @pytest.mark.parametrize("case", load_cases("dns", "ai_cases.yaml"))
    def test_case(self, case, fw, teardown_registry):
        self.execute_case(fw.dns, case, teardown_registry)
