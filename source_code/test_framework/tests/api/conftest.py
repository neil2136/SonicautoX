import pytest
from tests.api.bin.api_helpers import TeardownRegistry


@pytest.fixture(scope="function")
def teardown_registry(sonicos_api):
    """
    函数级 teardown 注册器。
    测试结束后按注册的逆序执行清理操作，异常只打印警告，不影响测试结果。
    """
    registry = TeardownRegistry()
    yield registry
    registry.run()


@pytest.fixture(scope="module", autouse=True)
def keepalive(sonicos_api, auth_token):
    """每个测试模块开始时发送心跳，防止长时间测试中 token 过期。"""
    sonicos_api.check_heartbeat()
    yield
