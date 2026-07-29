from src.firewall.resources.base import BaseResource


class AddressGroupResource(BaseResource):
    """地址组"""
    ENDPOINT = "/sonicos/address-groups/ipv4"
    RESOURCE_KEY = "address_groups"
    ITEM_KEY = "ipv4"
