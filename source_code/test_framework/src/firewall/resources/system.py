from src.firewall.resources.base import BaseResource


class SystemResource(BaseResource):
    """系统设置"""
    ENDPOINT = "/sonicos/system"
    RESOURCE_KEY = "system"
    ITEM_KEY = ""

    def list(self) -> list:
        r = self._api._request("GET", self.ENDPOINT)
        r.raise_for_status()
        return [r.json()]

    def get(self, name: str = None):
        r = self._api._request("GET", self.ENDPOINT)
        r.raise_for_status()
        return r.json()

    def create(self, payload: dict, commit: bool = True) -> dict:
        raise NotImplementedError("系统设置不支持创建，请使用 update()")

    def delete(self, name: str, commit: bool = True) -> bool:
        raise NotImplementedError("系统设置不支持删除")

    def update(self, name: str = None, payload: dict = None, commit: bool = True) -> dict:
        r = self._api._request("PUT", self.ENDPOINT, json=payload)
        r.raise_for_status()
        if commit:
            self._api.post_pending_config()
        return r.json()
