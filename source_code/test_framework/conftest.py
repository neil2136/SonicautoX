import pytest
import os
import sys
from pathlib import Path

# 添加 src 到 Python 路径
sys.path.insert(0, str(Path(__file__).parent / "src"))

# 加载环境变量
from dotenv import load_dotenv
load_dotenv()

# 导入 fixtures
from src.core.utils.config import Config
from src.core.utils.api_client import APIClient
from src.core.utils.cli_client import CLIClient
from src.firewall.sonicos_api import SonicOSAPI
from src.firewall.sonicos_cli import SonicOSCLI
from src.core.utils.logger import Logger

# 自动标记映射：路径片段 → marker 名称
LAYER_MARKERS = {"unit", "api", "cli", "functional", "ui", "integration", "acl"}
FEATURE_MARKER_MAP = {
    "/api/interfaces/":      "interfaces",
    "/api/access_rules/":    "access_rules",
    "/api/nat_policies/":    "nat",
    "/api/zones/":           "zones",
    "/api/address_objects/": "address_objects",
    "/api/address_groups/":  "address_groups",
    "/api/services/":        "services",
    "/api/vpn/":             "vpn",
    "/api/routing/":         "routing",
    "/api/dhcp/":            "dhcp",
    "/api/dns/":             "dns",
    "/api/system/":          "system",
    "/api/users/":           "users",
}


# 全局配置
@pytest.fixture(scope="session")
def config() -> Config:
    """加载配置"""
    return Config()

# 日志
@pytest.fixture(scope="session")
def logger(config: Config) -> Logger:
    """初始化日志"""
    return Logger(config.LOG_LEVEL)

# API 客户端
@pytest.fixture(scope="session")
def api_client(config: Config, logger: Logger) -> APIClient:
    """API 客户端"""
    return APIClient(
        base_url=config.API_BASE_URL,
        timeout=config.API_TIMEOUT,
        logger=logger
    )

# CLI 客户端
@pytest.fixture(scope="session")
def cli_client(config: Config, logger: Logger) -> CLIClient:
    """CLI 客户端"""
    return CLIClient(
        host=config.FIREWALL_HOST,
        username=config.FIREWALL_USERNAME,
        password=config.FIREWALL_PASSWORD,
        port=config.FIREWALL_SSH_PORT,
        logger=logger
    )

# SonicOS API
@pytest.fixture(scope="session")
def sonicos_api(config: Config, logger: Logger) -> SonicOSAPI:
    """SonicOS API 客户端"""
    return SonicOSAPI(
        host=config.FIREWALL_HOST,
        username=config.FIREWALL_USERNAME,
        password=config.FIREWALL_PASSWORD,
        port=config.FIREWALL_API_PORT,
        logger=logger
    )

# SonicOS CLI
@pytest.fixture(scope="session")
def sonicos_cli(config: Config, logger: Logger) -> SonicOSCLI:
    """SonicOS CLI 客户端"""
    return SonicOSCLI(
        host=config.FIREWALL_HOST,
        username=config.FIREWALL_USERNAME,
        password=config.FIREWALL_PASSWORD,
        port=config.FIREWALL_SSH_PORT,
        logger=logger
    )

# 认证 Token
@pytest.fixture(scope="session")
def auth_token(sonicos_api: SonicOSAPI, config: Config) -> str:
    """获取认证 Token"""
    try:
        return sonicos_api.login(
            username=config.FIREWALL_USERNAME,
            password=config.FIREWALL_PASSWORD
        )
    except Exception as e:
        pytest.skip(f"Failed to login: {e}")

# FirewallResources 聚合对象 — 供所有测试层使用
@pytest.fixture(scope="session")
def fw(sonicos_api: SonicOSAPI, auth_token: str):
    """SonicOS 资源操作统一入口（auth_token 确保登录完成后再使用）"""
    from src.firewall.resources import FirewallResources
    return FirewallResources(sonicos_api)

# 拓扑配置
@pytest.fixture(scope="session")
def topology_config(config: Config):
    """加载网络拓扑配置"""
    import json
    from pathlib import Path
    topo_file = Path("topology") / config.TOPOLOGY_FILE
    if topo_file.exists():
        with open(topo_file) as f:
            return json.load(f)
    return None

@pytest.fixture(scope="session", autouse=True)
def setup_environment():
    """设置测试环境"""
    os.environ.setdefault("ENV", "test")
    os.environ.setdefault("LOG_LEVEL", "INFO")
    yield

@pytest.fixture(scope="session")
def run_id():
    """生成运行 ID"""
    from datetime import datetime
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def pytest_configure(config):
    """pytest 配置钩子 — 注册所有自定义标记"""
    markers = [
        "unit: Unit tests",
        "api: API tests",
        "cli: CLI tests",
        "acl: ACL functionality tests",
        "integration: Integration tests",
        "slow: Slow running tests",
        "smoke: Smoke tests",
        "functional: Functional tests",
        "ui: UI tests with Playwright",
        "regression: Full regression suite",
        "negative: Error/rejection path tests",
        "parallel_safe: Safe for concurrent execution",
        "interfaces: Interface config tests",
        "access_rules: Access rule tests",
        "nat: NAT policy tests",
        "zones: Zone config tests",
        "address_objects: Address object tests",
        "address_groups: Address group tests",
        "services: Service object tests",
        "vpn: VPN tests",
        "routing: Routing tests",
        "dhcp: DHCP tests",
        "dns: DNS tests",
        "system: System settings tests",
        "users: User management tests",
    ]
    for m in markers:
        config.addinivalue_line("markers", m)


def pytest_collection_modifyitems(config, items):
    """修改测试收集 — 根据路径自动添加 layer 和 feature 标记"""
    for item in items:
        path = str(item.fspath)
        # Layer 标记：使用独立 if，允许多个标记同时命中
        for layer in LAYER_MARKERS:
            if f"/{layer}/" in path or path.endswith(f"/{layer}"):
                item.add_marker(getattr(pytest.mark, layer))
        # Feature 标记：仅 api 层子目录
        for segment, marker_name in FEATURE_MARKER_MAP.items():
            if segment in path:
                item.add_marker(getattr(pytest.mark, marker_name))
