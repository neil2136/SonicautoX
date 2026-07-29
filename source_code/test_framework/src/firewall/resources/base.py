"""
BaseResource: 通用 CRUD 基类，所有 SonicOS 资源类继承此类。
提供 list/get/create/update/delete/ensure_exists/ensure_absent 方法。
"""
from typing import Optional


class BaseResource:
    ENDPOINT: str = ""           # e.g. "/sonicos/access-rules/ipv4"
    RESOURCE_KEY: str = ""       # 响应 JSON 中的集合键，e.g. "access_rules"
    ITEM_KEY: str = ""           # 单条记录的嵌套键，e.g. "ipv4"
    NAME_FIELD: str = "name"     # 用于按名称匹配的字段
    NAME_URL_SEGMENT: str = "name"  # URL 中的名称段，e.g. /ENDPOINT/name/<value>

    def __init__(self, api):
        # api: SonicOSAPI 实例
        self._api = api

    def list(self) -> list:
        """获取所有资源列表"""
        r = self._api._request("GET", self.ENDPOINT)
        r.raise_for_status()
        return r.json().get(self.RESOURCE_KEY, [])

    def get(self, name: str) -> Optional[dict]:
        """按名称获取单个资源，不存在返回 None"""
        for item in self.list():
            inner = item.get(self.ITEM_KEY, item)
            if inner.get(self.NAME_FIELD) == name:
                return inner
        return None

    def create(self, payload: dict, commit: bool = True) -> dict:
        """创建资源"""
        r = self._api._request("POST", self.ENDPOINT, json=payload)
        r.raise_for_status()
        if commit:
            self._api.post_pending_config()
        return r.json()

    def update(self, name: str, payload: dict, commit: bool = True) -> dict:
        """更新资源"""
        url = f"{self.ENDPOINT}/{self.NAME_URL_SEGMENT}/{name}"
        r = self._api._request("PUT", url, json=payload)
        r.raise_for_status()
        if commit:
            self._api.post_pending_config()
        return r.json()

    def delete(self, name: str, commit: bool = True) -> bool:
        """删除资源"""
        url = f"{self.ENDPOINT}/{self.NAME_URL_SEGMENT}/{name}"
        r = self._api._request("DELETE", url)
        r.raise_for_status()
        if commit:
            self._api.post_pending_config()
        return True

    def ensure_exists(self, payload: dict, name: str) -> dict:
        """幂等创建：已存在则直接返回，不存在则创建"""
        existing = self.get(name)
        if existing is not None:
            return existing
        return self.create(payload)

    def ensure_absent(self, name: str) -> bool:
        """幂等删除：不存在则直接返回 True，存在则删除"""
        if self.get(name) is None:
            return True
        return self.delete(name)
