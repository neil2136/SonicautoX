from src.firewall.resources.base import BaseResource


class AccessRuleResource(BaseResource):
    """访问控制规则（IPv4）"""
    ENDPOINT = "/sonicos/access-rules/ipv4"
    RESOURCE_KEY = "access_rules"
    ITEM_KEY = "ipv4"
