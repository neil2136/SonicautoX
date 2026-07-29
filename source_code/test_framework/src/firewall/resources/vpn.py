from src.firewall.resources.base import BaseResource


class VpnResource(BaseResource):
    """VPN 策略（Site-to-Site）"""
    ENDPOINT = "/sonicos/vpn/policies/tunnel-interface"
    RESOURCE_KEY = "vpn_policies"
    ITEM_KEY = "tunnel_interface"
