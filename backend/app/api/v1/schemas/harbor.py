from pydantic import BaseModel
from typing import Optional, List, Any, Dict
from datetime import datetime


class HarborConfig(BaseModel):
    harbor_url: str = ""
    harbor_username: str = ""
    harbor_password: str = ""


class HarborConfigRead(BaseModel):
    harbor_url: str
    harbor_username: str
    harbor_password: str  # returned as-is (no masking in this phase)


class HarborTestRequest(BaseModel):
    harbor_url: Optional[str] = None
    harbor_username: Optional[str] = None
    harbor_password: Optional[str] = None


class HarborTestResult(BaseModel):
    success: bool
    message: str
    version: Optional[str] = None


class HarborImageSearchRequest(BaseModel):
    query: Optional[str] = None
    project: Optional[str] = None
    page: int = 1
    page_size: int = 20


class HarborRepository(BaseModel):
    name: str
    project: Optional[str] = None
    pull_count: Optional[int] = None
    artifact_count: Optional[int] = None
    update_time: Optional[str] = None
    description: Optional[str] = None


class HarborImageSearchResult(BaseModel):
    repositories: List[HarborRepository]
    total: int
    page: int
    page_size: int


class HarborRegistryCreate(BaseModel):
    name: str
    url: str
    username: Optional[str] = None
    password: Optional[str] = None
    is_default: bool = False


class HarborRegistryUpdate(BaseModel):
    name: Optional[str] = None
    url: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    is_default: Optional[bool] = None
    is_active: Optional[bool] = None


class HarborRegistryRead(HarborRegistryCreate):
    id: int
    is_active: bool
    created_at: datetime
    model_config = {"from_attributes": True}


class HealthResult(BaseModel):
    healthy: bool
    message: str
