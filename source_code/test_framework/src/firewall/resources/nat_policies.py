from src.firewall.resources.base import BaseResource


class NatResource(BaseResource):
    """NAT 策略"""
    ENDPOINT = "/sonicos/nat-policies/ipv4"
    RESOURCE_KEY = "nat_policies"
    ITEM_KEY = "ipv4"
