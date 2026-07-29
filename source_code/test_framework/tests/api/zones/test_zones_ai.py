import pytest
from tests.api.bin.api_helpers import CRUDBaseTest, load_cases

"""
安全区域（Zones）API 测试模块。
数据驱动测试，测试用例从 YAML 文件加载。
"""

pytestmark = [
    pytest.mark.api,
    pytest.mark.zones,
    pytest.mark.xdist_group('zones'),
]


class TestZones(CRUDBaseTest):
    """
    安全区域 API 测试。

    继承 CRUDBaseTest 基类，自动获得增删改查测试能力。
    数据来源：tests/api/data/zones/cases.yaml
    每个测试用例通过参数化方式执行。
    """

    FEATURE = 'zones'
    RESOURCE_KEY = 'zones'
    ITEM_KEY = 'zone'

    @pytest.mark.parametrize('case', load_cases('zones', 'ai_cases.yaml'))
    def test_case(self, case: dict, fw, teardown_registry) -> None:
        """
        参数化测试用例执行。

        :param case: 从 YAML 加载的测试用例字典
        :param fw: 防火墙客户端 fixture
        :param teardown_registry: 清理注册 fixture
        """
        self.execute_case(fw.zones, case, teardown_registry)