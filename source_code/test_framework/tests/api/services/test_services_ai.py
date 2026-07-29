import pytest
from tests.api.bin.api_helpers import CRUDBaseTest, load_cases

pytestmark = [
    pytest.mark.api,
    pytest.mark.services,
    pytest.mark.xdist_group("services"),
]


class TestServices(CRUDBaseTest):
    """
    服务对象 API 测试。
    数据来源：tests/api/data/services/cases.yaml
    """
    FEATURE = "services"
    RESOURCE_KEY = "service_objects"
    ITEM_KEY = ""

    @pytest.mark.parametrize("case", load_cases("services", "ai_cases.yaml"))
    def test_case(self, case, fw, teardown_registry):
        self.execute_case(fw.services, case, teardown_registry)
