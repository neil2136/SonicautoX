import pytest
from tests.api.bin.api_helpers import CRUDBaseTest, load_cases

pytestmark = [
    pytest.mark.api,
    pytest.mark.interfaces,
    pytest.mark.xdist_group("interfaces"),
]


class TestInterfaces(CRUDBaseTest):
    @pytest.mark.parametrize("case", load_cases("interfaces", "ai_cases.yaml"))
    def test_case(self, case: dict, fw, teardown_registry) -> None:
        self.execute_case(getattr(fw, "interfaces"), case, teardown_registry)
