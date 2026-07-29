import pytest
from tests.api.bin.api_helpers import CRUDBaseTest, load_cases

pytestmark = [
    pytest.mark.api,
    pytest.mark.address_groups,
    pytest.mark.xdist_group("address_groups"),
]


class TestAddressGroups(CRUDBaseTest):
    """
    地址组 API 测试。
    数据来源：tests/api/data/address_groups/cases.yaml
    """
    FEATURE = "address_groups"
    RESOURCE_KEY = "address_groups"
    ITEM_KEY = "ipv4"

    @pytest.mark.parametrize("case", load_cases("address_groups", "ai_cases.yaml"))
    def test_case(self, case, fw, teardown_registry):
        self.execute_case(fw.address_groups, case, teardown_registry)
