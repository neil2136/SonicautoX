from pydantic import BaseModel, model_validator
from typing import Optional, List, Any, Dict
from datetime import datetime


class NodeSummary(BaseModel):
    id: int
    name: str
    node_type: str
    ip_address: Optional[str] = None
    serial_number: Optional[str] = None
    model: Optional[str] = None

    model_config = {"from_attributes": True}


class VMHostSummary(BaseModel):
    id: int
    name: str
    ip: Optional[str] = None
    lan_address: Optional[str] = None
    ssh_status: str = "unknown"

    model_config = {"from_attributes": True}


class TestbedContainerCreate(BaseModel):
    name: str
    image: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    env_vars: Optional[Dict[str, Any]] = None


class TestbedContainerUpdate(BaseModel):
    name: Optional[str] = None
    image: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    env_vars: Optional[Dict[str, Any]] = None


class TestbedContainerRead(TestbedContainerCreate):
    id: int
    testbed_id: int

    model_config = {"from_attributes": True}


class TestbedWebAppCreate(BaseModel):
    name: str
    url: Optional[str] = None
    description: Optional[str] = None


class TestbedWebAppUpdate(BaseModel):
    name: Optional[str] = None
    url: Optional[str] = None
    description: Optional[str] = None


class TestbedWebAppRead(TestbedWebAppCreate):
    id: int
    testbed_id: int

    model_config = {"from_attributes": True}


class TestbedCreate(BaseModel):
    name: str
    description: Optional[str] = None
    status: str = "available"
    testbed_type: Optional[str] = None
    visibility: str = "private"
    owner_id: Optional[int] = None
    notes: Optional[str] = None
    env_vars: Optional[Dict[str, Any]] = None


class TestbedUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    testbed_type: Optional[str] = None
    visibility: Optional[str] = None
    owner_id: Optional[int] = None
    notes: Optional[str] = None
    env_vars: Optional[Dict[str, Any]] = None


class TestbedStatusPatch(BaseModel):
    status: str


class TestbedReservationPatch(BaseModel):
    status: str
    reserved_by_id: Optional[int] = None
    reserved_until: Optional[datetime] = None
    notes: Optional[str] = None


class TestbedRead(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    status: str
    testbed_type: Optional[str] = None
    visibility: str
    owner_id: Optional[int] = None
    reserved_by_id: Optional[int] = None
    reserved_at: Optional[datetime] = None
    reserved_until: Optional[datetime] = None
    notes: Optional[str] = None
    env_vars: Optional[Dict[str, Any]] = None
    created_at: datetime
    nodes: List[NodeSummary] = []
    vm_hosts: List[VMHostSummary] = []
    containers: List[TestbedContainerRead] = []
    web_apps: List[TestbedWebAppRead] = []
    member_count: int = 0
    host_count: int = 0
    container_count: int = 0

    @model_validator(mode='after')
    def compute_counts(self):
        self.member_count = len(self.nodes)
        self.host_count = len(self.vm_hosts)
        self.container_count = len(self.containers)
        return self

    model_config = {"from_attributes": True}


class LookupCreate(BaseModel):
    category: str
    value: str
    label: Optional[str] = None
    sort_order: int = 0
    is_active: bool = True


class LookupUpdate(BaseModel):
    value: Optional[str] = None
    label: Optional[str] = None
    sort_order: Optional[int] = None
    is_active: Optional[bool] = None


class LookupRead(LookupCreate):
    id: int

    model_config = {"from_attributes": True}
