from src.firewall.resources.base import BaseResource


class DhcpResource(BaseResource):
    """DHCP 服务器配置"""
    ENDPOINT = "/sonicos/dhcp/server/scope"
    RESOURCE_KEY = "dhcp_scopes"
    ITEM_KEY = ""

    def get(self, name: str):
        for item in self.list():
            if item.get(self.NAME_FIELD) == name:
                return item
        return None
