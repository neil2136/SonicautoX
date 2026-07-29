from pydantic import BaseModel, EmailStr, field_validator
from typing import Optional
import re


class PermissionsRead(BaseModel):
    hosts: bool = True
    testbeds: bool = True
    nodes: bool = True
    automation: bool = True
    harbor: bool = True
    settings: bool = False

    model_config = {"from_attributes": True}


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    user_id: int
    role: str  # "admin" | "user"
    email: Optional[str] = None
    permissions: PermissionsRead


class TokenPayload(BaseModel):
    sub: str
    exp: int


class UserCreate(BaseModel):
    username: str
    password: str
    email: Optional[EmailStr] = None

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        if not re.search(r"[A-Z]", v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not re.search(r"[0-9@#$%^&+=!]", v):
            raise ValueError("Password must contain at least one digit or special character")
        return v

    @field_validator("username")
    @classmethod
    def username_valid(cls, v: str) -> str:
        if len(v) < 3:
            raise ValueError("Username must be at least 3 characters")
        if not re.match(r"^[a-zA-Z0-9_.-]+$", v):
            raise ValueError("Username may only contain letters, digits, _ . -")
        return v


class UserRead(BaseModel):
    id: int
    username: str
    email: Optional[str] = None
    is_active: bool
    is_superuser: bool
    permissions: Optional[PermissionsRead] = None

    model_config = {"from_attributes": True}


class UserNameRead(BaseModel):
    id: int
    username: str

    model_config = {"from_attributes": True}


class UserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    password: Optional[str] = None
    is_active: Optional[bool] = None
    permissions: Optional[PermissionsRead] = None


class PasswordChange(BaseModel):
    current_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        return v
