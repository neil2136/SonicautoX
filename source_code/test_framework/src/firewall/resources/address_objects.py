from src.firewall.resources.base import BaseResource


class AddressObjectResource(BaseResource):
    """地址对象（IPv4）"""
    ENDPOINT = "/sonicos/address-objects/ipv4"
    RESOURCE_KEY = "address_objects"
    ITEM_KEY = "ipv4"
