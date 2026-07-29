"""
access_rules 模块级前置条件 fixture。
创建 negative 用例需要的同名规则，测试结束后清理。
"""
import pytest

# 为 create_duplicate_rule 负向测试预先创建同名规则
_DUPLICATE_RULE_PAYLOAD = {
    "access_rules": [
        {
            "ipv4": {
                "name": "LAN_TO_WAN_DUPLICATE",
                "action": "allow",
                "enable": True,
                "from": "LAN",
                "to": "WAN",
                "source": {"address": {"any": True}, "port": {"any": True}},
                "destination": {"address": {"any": True}},
                "service": {"any": True},
            }
        }
    ]
}


@pytest.fixture(scope="module")
def duplicate_rule_prereq(fw):
    """在模块级别预创建 LAN_TO_WAN_DUPLICATE 规则，供负向用例使用。"""
    fw.access_rules.ensure_exists(_DUPLICATE_RULE_PAYLOAD, name="LAN_TO_WAN_DUPLICATE")
    yield
    fw.access_rules.ensure_absent("LAN_TO_WAN_DUPLICATE")
