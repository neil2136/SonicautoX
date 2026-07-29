import pytest
from tests.api.bin.api_helpers import CRUDBaseTest, load_cases

pytestmark = [
    pytest.mark.api,
    pytest.mark.users,
    pytest.mark.xdist_group("users"),
]


class TestUsers(CRUDBaseTest):
    """
    本地用户管理 API 测试。
    数据来源：tests/api/data/users/cases.yaml
    """
    FEATURE = "users"
    RESOURCE_KEY = "users"
    ITEM_KEY = "user"

    @pytest.mark.parametrize("case", load_cases("users", "ai_cases.yaml"))
    def test_case(self, case, fw, teardown_registry):
        self.execute_case(fw.users, case, teardown_registry)
