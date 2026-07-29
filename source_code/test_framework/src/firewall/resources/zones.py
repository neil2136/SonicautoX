from src.firewall.resources.base import BaseResource


class ZoneResource(BaseResource):
    """安全区域"""
    ENDPOINT = "/sonicos/zones"
    RESOURCE_KEY = "zones"
    ITEM_KEY = "zone"
