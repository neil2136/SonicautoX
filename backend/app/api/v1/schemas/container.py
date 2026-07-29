from typing import Optional, List, Dict
from datetime import datetime
from pydantic import BaseModel


class ContainerSyntaxCreate(BaseModel):
    name: str
    syntax: Optional[str] = None
    created_by: Optional[str] = None


class ContainerSyntaxUpdate(BaseModel):
    name: Optional[str] = None
    syntax: Optional[str] = None
    created_by: Optional[str] = None


class ContainerSyntaxRead(ContainerSyntaxCreate):
    id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    model_config = {"from_attributes": True}


class DeployRequest(BaseModel):
    image: str
    name: Optional[str] = None
    ports: Optional[List[str]] = None
    env: Optional[Dict[str, str]] = None
    volumes: Optional[List[str]] = None
    command: Optional[str] = None
    detach: bool = True


class RunCommandRequest(BaseModel):
    command: str
