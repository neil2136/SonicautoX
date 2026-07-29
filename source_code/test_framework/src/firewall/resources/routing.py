from src.firewall.resources.base import BaseResource


class RoutingResource(BaseResource):
    """静态路由"""
    ENDPOINT = "/sonicos/routing/ipv4"
    RESOURCE_KEY = "routing_policies"
    ITEM_KEY = "ipv4"
    NAME_FIELD = "metric"  # 路由无名字，用 metric+destination 标识；子类可按需覆盖
