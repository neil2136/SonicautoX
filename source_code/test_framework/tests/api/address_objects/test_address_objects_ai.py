import pytest
from tests.api.bin.api_helpers import CRUDBaseTest, load_cases

pytestmark = [
    pytest.mark.api,
    pytest.mark.address_objects,
    pytest.mark.xdist_group("address_objects"),
]


class TestAddressObjects(CRUDBaseTest):
    """
    地址对象 API 测试（Host/Network/Range/FQDN）。
    数据来源：tests/api/data/address_objects/cases.yaml
    """
    FEATURE = "address_objects"
    RESOURCE_KEY = "address_objects"
    ITEM_KEY = "ipv4"

    @pytest.mark.parametrize("case", load_cases("address_objects", "ai_cases.yaml"))
    def test_case(self, case, fw, teardown_registry):
        self.execute_case(fw.address_objects, case, teardown_registry)
