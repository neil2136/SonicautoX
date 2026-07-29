from src.firewall.resources.base import BaseResource


class InterfaceResource(BaseResource):
    """物理/虚拟接口配置（IPv4）。物理接口不支持创建和删除。"""
    ENDPOINT = "/sonicos/interfaces/ipv4"
    RESOURCE_KEY = "interfaces"
    ITEM_KEY = "ipv4"

    def create(self, payload: dict, commit: bool = True) -> dict:
        raise NotImplementedError("物理接口不支持创建，请使用 update() 修改配置")

    def delete(self, name: str, commit: bool = True) -> bool:
        raise NotImplementedError("物理接口不支持删除")

    def get_by_name_url(self, name: str) -> dict:
        """通过 URL 路径直接获取单个接口（更高效）"""
        r = self._api._request("GET", f"{self.ENDPOINT}/name/{name}")
        r.raise_for_status()
        data = r.json()
        ifaces = data.get("interfaces", [])
        if ifaces:
            return ifaces[0].get("ipv4", {})
        return {}
