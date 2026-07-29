import pytest
from tests.api.bin.api_helpers import CRUDBaseTest, load_cases

pytestmark = [
    pytest.mark.api,
    pytest.mark.system,
    pytest.mark.xdist_group("system"),
]


class TestSystem(CRUDBaseTest):
    """
    系统设置 API 测试。
    数据来源：tests/api/data/system/cases.yaml
    """
    FEATURE = "system"
    RESOURCE_KEY = "system"
    ITEM_KEY = ""

    @pytest.mark.parametrize("case", load_cases("system", "ai_cases.yaml"))
    def test_case(self, case, fw, teardown_registry):
        self.execute_case(fw.system, case, teardown_registry)
