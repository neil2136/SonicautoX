"""
FirewallResources: 所有 SonicOS 资源类的聚合入口。
在 conftest.py 中作为 session-scoped `fw` fixture 注入，供所有测试层使用。
"""
from src.firewall.resources.interfaces import InterfaceResource
from src.firewall.resources.access_rules import AccessRuleResource
from src.firewall.resources.address_objects import AddressObjectResource
from src.firewall.resources.address_groups import AddressGroupResource
from src.firewall.resources.zones import ZoneResource
from src.firewall.resources.nat_policies import NatResource
from src.firewall.resources.services import ServiceResource
from src.firewall.resources.dhcp import DhcpResource
from src.firewall.resources.routing import RoutingResource
from src.firewall.resources.vpn import VpnResource
from src.firewall.resources.dns import DnsResource
from src.firewall.resources.system import SystemResource
from src.firewall.resources.users import UserResource


class FirewallResources:
    """
    SonicOS 资源操作统一入口。
    通过 fw fixture 注入测试类，任何测试层均可调用。

    用法：
        def test_something(self, fw):
            fw.interfaces.get("X2")
            fw.access_rules.ensure_exists(payload, "my_rule")
    """

    def __init__(self, api):
        self.interfaces      = InterfaceResource(api)
        self.access_rules    = AccessRuleResource(api)
        self.address_objects = AddressObjectResource(api)
        self.address_groups  = AddressGroupResource(api)
        self.zones           = ZoneResource(api)
        self.nat             = NatResource(api)
        self.services        = ServiceResource(api)
        self.dhcp            = DhcpResource(api)
        self.routing         = RoutingResource(api)
        self.vpn             = VpnResource(api)
        self.dns             = DnsResource(api)
        self.system          = SystemResource(api)
        self.users           = UserResource(api)
