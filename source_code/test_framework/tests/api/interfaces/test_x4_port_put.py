import pytest
from tests.api.bin.api_helpers import CRUDBaseTest, load_cases


class TestInterfacesX4Lan(CRUDBaseTest):
    @pytest.mark.parametrize("case", load_cases("interfaces", "x4_port_put_cases.yaml"))
    def test_case(self, case, fw, teardown_registry):
        self.execute_case(getattr(fw, "interfaces"), case, teardown_registry)