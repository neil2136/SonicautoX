from pydantic import BaseModel
from typing import Any, Optional
from datetime import datetime


class FirewallEndpointCreate(BaseModel):
    platform: str = "Gen7"
    module: str
    method: str
    endpoint: str
    request_body: Optional[Any] = None
    response_body: Optional[Any] = None
    status_code: Optional[int] = None
    notes: Optional[str] = None


class FirewallEndpointUpdate(BaseModel):
    platform: Optional[str] = None
    module: Optional[str] = None
    method: Optional[str] = None
    endpoint: Optional[str] = None
    request_body: Optional[Any] = None
    response_body: Optional[Any] = None
    status_code: Optional[int] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None


class FirewallEndpointRead(BaseModel):
    id: int
    platform: str
    module: str
    method: str
    endpoint: str
    request_body: Optional[Any] = None
    response_body: Optional[Any] = None
    status_code: Optional[int] = None
    captured_at: Optional[datetime] = None
    notes: Optional[str] = None
    is_active: bool
    generated_yaml: Optional[str] = None

    model_config = {"from_attributes": True}


class FirewallEndpointBatchItem(BaseModel):
    platform: str = "Gen7"
    module: str
    method: str
    endpoint: str
    request_body: Optional[Any] = None
    response_body: Optional[Any] = None
    status_code: Optional[int] = None
    notes: Optional[str] = None


class SyncRequest(BaseModel):
    module: str
    host_id: int
    yaml_content: Optional[str] = None   # override generated_yaml if provided
