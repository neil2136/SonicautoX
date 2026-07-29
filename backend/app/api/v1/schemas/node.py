from pydantic import BaseModel
from typing import Optional, Any, Dict, List
from datetime import datetime


# -------- Node Templates --------

class NodeTemplateBase(BaseModel):
    name: str
    node_type: str
    description: Optional[str] = None
    schema_definition: Optional[Dict[str, Any]] = None
    template_data: Optional[List[Dict[str, Any]]] = None
    is_default: bool = False


class NodeTemplateCreate(NodeTemplateBase):
    pass


class NodeTemplateUpdate(BaseModel):
    name: Optional[str] = None
    node_type: Optional[str] = None
    description: Optional[str] = None
    schema_definition: Optional[Dict[str, Any]] = None
    template_data: Optional[List[Dict[str, Any]]] = None
    is_default: Optional[bool] = None


class NodeTemplateRead(NodeTemplateBase):
    id: int
    created_at: datetime
    model_config = {"from_attributes": True}


# -------- Nodes --------

class NodeCreate(BaseModel):
    name: str
    node_type: str
    template_id: Optional[int] = None
    ip_address: Optional[str] = None
    port: int = 22
    username: Optional[str] = None
    password: Optional[str] = None
    enable_password: Optional[str] = None
    ssh_key: Optional[str] = None
    extra_data: Optional[Dict[str, Any]] = None
    is_active: bool = True
    description: Optional[str] = None
    # Phase 3 fields
    platform: Optional[List[str]] = None
    physical: bool = False
    interfaces: Optional[List[Dict[str, Any]]] = None
    custom_fields: Optional[Dict[str, Any]] = None
    env_vars: Optional[Dict[str, Any]] = None
    env_var_template_id: Optional[int] = None
    model: Optional[str] = None
    serial_number: Optional[str] = None
    asset_tag: Optional[str] = None
    reservation_status: str = "available"
    owner_id: Optional[int] = None
    created_by_id: Optional[int] = None
    reserved_by_id: Optional[int] = None
    reserved_at: Optional[datetime] = None
    reserved_until: Optional[datetime] = None
    reservation_notes: Optional[str] = None
    topology_metadata: Optional[Dict[str, Any]] = None
    port_ip: Optional[str] = None
    ssh_username: Optional[str] = None
    ssh_password: Optional[str] = None
    location: Optional[str] = None
    firmware: Optional[str] = None


class NodeUpdate(BaseModel):
    name: Optional[str] = None
    node_type: Optional[str] = None
    template_id: Optional[int] = None
    ip_address: Optional[str] = None
    port: Optional[int] = None
    username: Optional[str] = None
    password: Optional[str] = None
    enable_password: Optional[str] = None
    ssh_key: Optional[str] = None
    extra_data: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None
    description: Optional[str] = None
    # Phase 3 fields
    platform: Optional[List[str]] = None
    physical: Optional[bool] = None
    interfaces: Optional[List[Dict[str, Any]]] = None
    custom_fields: Optional[Dict[str, Any]] = None
    env_vars: Optional[Dict[str, Any]] = None
    env_var_template_id: Optional[int] = None
    model: Optional[str] = None
    serial_number: Optional[str] = None
    asset_tag: Optional[str] = None
    reservation_status: Optional[str] = None
    owner_id: Optional[int] = None
    created_by_id: Optional[int] = None
    reserved_by_id: Optional[int] = None
    reserved_at: Optional[datetime] = None
    reserved_until: Optional[datetime] = None
    reservation_notes: Optional[str] = None
    topology_metadata: Optional[Dict[str, Any]] = None
    port_ip: Optional[str] = None
    ssh_username: Optional[str] = None
    ssh_password: Optional[str] = None
    location: Optional[str] = None
    firmware: Optional[str] = None


class NodeRead(BaseModel):
    id: int
    name: str
    node_type: str
    template_id: Optional[int] = None
    ip_address: Optional[str] = None
    port: Optional[int] = None
    username: Optional[str] = None
    password: Optional[str] = None
    enable_password: Optional[str] = None
    ssh_key: Optional[str] = None
    extra_data: Optional[Dict[str, Any]] = None
    is_active: bool
    description: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    # Phase 3 fields
    platform: Optional[List[str]] = None
    physical: Optional[bool] = None
    interfaces: Optional[List[Dict[str, Any]]] = None
    custom_fields: Optional[Dict[str, Any]] = None
    env_vars: Optional[Dict[str, Any]] = None
    env_var_template_id: Optional[int] = None
    model: Optional[str] = None
    serial_number: Optional[str] = None
    asset_tag: Optional[str] = None
    reservation_status: Optional[str] = None
    owner_id: Optional[int] = None
    created_by_id: Optional[int] = None
    reserved_by_id: Optional[int] = None
    reserved_at: Optional[datetime] = None
    reserved_until: Optional[datetime] = None
    reservation_notes: Optional[str] = None
    topology_metadata: Optional[Dict[str, Any]] = None
    port_ip: Optional[str] = None
    ssh_username: Optional[str] = None
    ssh_password: Optional[str] = None
    location: Optional[str] = None
    firmware: Optional[str] = None
    model_config = {"from_attributes": True}


class NodeFullRead(NodeRead):
    template: Optional[NodeTemplateRead] = None
    model_config = {"from_attributes": True}


# -------- Reservation Patch --------

class NodeReservationPatch(BaseModel):
    reservation_status: str
    reserved_by_id: Optional[int] = None
    reserved_until: Optional[datetime] = None
    reservation_notes: Optional[str] = None


# -------- Import/Export --------

class NodeImportResult(BaseModel):
    created: int
    skipped: int


# Legacy schema kept for backward compat
class NodeConnectTest(BaseModel):
    node_id: int
