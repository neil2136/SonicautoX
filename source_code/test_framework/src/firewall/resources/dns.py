from src.firewall.resources.base import BaseResource


class DnsResource(BaseResource):
    """DNS 配置"""
    ENDPOINT = "/sonicos/dns"
    RESOURCE_KEY = "dns"
    ITEM_KEY = ""

    def list(self) -> list:
        r = self._api._request("GET", self.ENDPOINT)
        r.raise_for_status()
        data = r.json()
        # DNS 响应为单对象，非列表；包装为列表保持接口统一
        return [data.get(self.RESOURCE_KEY, data)]

    def get(self, name: str):
        items = self.list()
        return items[0] if items else None
