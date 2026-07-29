from src.firewall.resources.base import BaseResource


class ServiceResource(BaseResource):
    """服务对象"""
    ENDPOINT = "/sonicos/service-objects"
    RESOURCE_KEY = "service_objects"
    ITEM_KEY = ""

    def get(self, name: str):
        """服务对象无嵌套 ITEM_KEY，直接按 name 字段匹配"""
        for item in self.list():
            if item.get(self.NAME_FIELD) == name:
                return item
        return None
