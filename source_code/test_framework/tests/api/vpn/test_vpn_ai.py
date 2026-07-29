import pytest
from tests.api.bin.api_helpers import CRUDBaseTest, load_cases

pytestmark = [
    pytest.mark.api,
    pytest.mark.vpn,
    pytest.mark.xdist_group("vpn"),
]


class TestVpn(CRUDBaseTest):
    """
    VPN 策略 API 测试。
    数据来源：tests/api/data/vpn/cases.yaml
    """
    FEATURE = "vpn"
    RESOURCE_KEY = "vpn_policies"
    ITEM_KEY = "tunnel_interface"

    @pytest.mark.parametrize("case", load_cases("vpn", "ai_cases.yaml"))
    def test_case(self, case, fw, teardown_registry):
        self.execute_case(fw.vpn, case, teardown_registry)
