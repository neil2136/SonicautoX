import pytest
from tests.api.bin.api_helpers import CRUDBaseTest, load_cases

pytestmark = [
    pytest.mark.api,
    pytest.mark.access_rules,
    pytest.mark.xdist_group("access_rules"),
]


class TestIPv4AccessRules(CRUDBaseTest):
    """
    IPv4 访问控制规则 API 测试。
    数据来源：tests/api/data/access_rules/ipv4_cases.yaml
    负向用例（create_duplicate_rule）依赖 duplicate_rule_prereq fixture。
    """
    FEATURE = "access_rules"
    RESOURCE_KEY = "access_rules"
    ITEM_KEY = "ipv4"

    @pytest.mark.parametrize("case", load_cases("access_rules", "ai_cases.yaml"))
    def test_case(self, case, fw, teardown_registry, duplicate_rule_prereq):
        self.execute_case(fw.access_rules, case, teardown_registry)
