from pydantic import BaseModel
from typing import Optional, Any, Dict, List
from datetime import datetime


# ---- VMHost Schemas ----

class VMHostCreate(BaseModel):
    name: str
    type: Optional[str] = None
    ip: str
    lan_address: Optional[str] = None
    dmz_address: Optional[str] = None
    wlan_address: Optional[str] = None
    init_username: Optional[str] = None
    init_password: Optional[str] = None
    username: Optional[str] = None
    password_encrypted: Optional[str] = None
    os: Optional[str] = None
    application: Optional[str] = None
    location: Optional[str] = None
    zone: Optional[str] = None
    max_containers: int = 10
    owner_id: Optional[int] = None
    env_vars: Optional[Dict[str, Any]] = None
    setup_status: str = "pending"
    description: Optional[str] = None


class VMHostUpdate(BaseModel):
    name: Optional[str] = None
    type: Optional[str] = None
    ip: Optional[str] = None
    lan_address: Optional[str] = None
    dmz_address: Optional[str] = None
    wlan_address: Optional[str] = None
    init_username: Optional[str] = None
    init_password: Optional[str] = None
    username: Optional[str] = None
    password_encrypted: Optional[str] = None
    os: Optional[str] = None
    application: Optional[str] = None
    location: Optional[str] = None
    zone: Optional[str] = None
    max_containers: Optional[int] = None
    owner_id: Optional[int] = None
    env_vars: Optional[Dict[str, Any]] = None
    setup_status: Optional[str] = None
    description: Optional[str] = None


class VMHostRead(BaseModel):
    id: int
    name: str
    type: Optional[str] = None
    ip: Optional[str] = None
    lan_address: Optional[str] = None
    dmz_address: Optional[str] = None
    wlan_address: Optional[str] = None
    init_username: Optional[str] = None
    init_password: Optional[str] = None
    username: Optional[str] = None
    password_encrypted: Optional[str] = None
    os: Optional[str] = None
    application: Optional[str] = None
    location: Optional[str] = None
    zone: Optional[str] = None
    max_containers: Optional[int] = None
    owner_id: Optional[int] = None
    env_vars: Optional[Dict[str, Any]] = None
    setup_status: Optional[str] = None
    ssh_status: Optional[str] = None
    last_ssh_check: Optional[datetime] = None
    description: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class VMHostStatusRead(BaseModel):
    id: int
    name: str
    ip: Optional[str] = None
    ssh_status: Optional[str] = None
    last_ssh_check: Optional[datetime] = None

    model_config = {"from_attributes": True}


class EnvVarUpdate(BaseModel):
    env_vars: Dict[str, Any]


# ---- EnvVarTemplate Schemas ----

class EnvVarTemplateCreate(BaseModel):
    name: str
    description: Optional[str] = None
    variables: Optional[List[Dict[str, Any]]] = None   # [{key, value, description}]
    is_default: bool = False


class EnvVarTemplateUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    variables: Optional[List[Dict[str, Any]]] = None
    is_default: Optional[bool] = None


class EnvVarTemplateRead(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    variables: Optional[List[Dict[str, Any]]] = None
    is_default: bool
    created_at: datetime

    model_config = {"from_attributes": True}
