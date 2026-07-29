from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, JSON, func
from app.core.database import Base


class SystemSetting(Base):
    """Generic key-value settings store."""
    __tablename__ = "system_settings"
    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(200), unique=True, nullable=False)
    value = Column(JSON, nullable=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now(), server_default=func.now())


class HarborRegistry(Base):
    """Multi-registry support for Harbor."""
    __tablename__ = "harbor_registries"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    url = Column(String(500), nullable=False)
    username = Column(String(200), nullable=True)
    password = Column(Text, nullable=True)      # store as-is (no encryption this phase)
    is_default = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
