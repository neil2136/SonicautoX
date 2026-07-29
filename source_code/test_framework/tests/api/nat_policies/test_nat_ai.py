import pytest
from tests.api.bin.api_helpers import CRUDBaseTest, load_cases

pytestmark = [
    pytest.mark.api,
    pytest.mark.nat,
    pytest.mark.xdist_group("nat_policies"),
]


class TestNatPolicies(CRUDBaseTest):
    """
    NAT 策略 API 测试。
    数据来源：tests/api/data/nat_policies/cases.yaml
    """
    FEATURE = "nat_policies"
    RESOURCE_KEY = "nat_policies"
    ITEM_KEY = "ipv4"

    @pytest.mark.parametrize("case", load_cases("nat_policies", "ai_cases.yaml"))
    def test_case(self, case, fw, teardown_registry):
        self.execute_case(fw.nat, case, teardown_registry)
