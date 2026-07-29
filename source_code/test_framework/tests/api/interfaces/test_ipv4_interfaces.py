import pytest
from tests.api.bin.api_helpers import CRUDBaseTest, load_cases

pytestmark = [
    pytest.mark.api,
    pytest.mark.interfaces,
    pytest.mark.xdist_group("interfaces"),
]


class TestIPv4Interfaces(CRUDBaseTest):
    """
    IPv4 接口配置 API 测试。
    数据来源：tests/api/data/interfaces/ipv4_cases.yaml
    每个 YAML 条目对应一个参数化 case，包含完整 testplan 说明。
    """
    FEATURE = "interfaces"
    RESOURCE_KEY = "interfaces"
    ITEM_KEY = "ipv4"

    @pytest.mark.parametrize("case", load_cases("interfaces", "ai_cases.yaml"))
    def test_case(self, case, fw, teardown_registry):
        self.execute_case(fw.interfaces, case, teardown_registry)
