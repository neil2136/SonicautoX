from src.firewall.resources.base import BaseResource


class UserResource(BaseResource):
    """本地用户管理"""
    ENDPOINT = "/sonicos/users/local"
    RESOURCE_KEY = "users"
    ITEM_KEY = "user"
