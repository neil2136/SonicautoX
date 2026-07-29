"""Phase 8 models: Connections (topology), FileSyncFolder, GitRepo, AuditLog."""
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey, JSON, func, Float
from sqlalchemy.orm import relationship
from app.core.database import Base


class Connection(Base):
    """Network topology edge — connects two node interfaces."""
    __tablename__ = "connections"

    id = Column(Integer, primary_key=True, index=True)
    source_node_id = Column(Integer, ForeignKey("nodes.id"), nullable=False)
    source_interface = Column(String(100), nullable=True)
    target_node_id = Column(Integer, ForeignKey("nodes.id"), nullable=False)
    target_interface = Column(String(100), nullable=True)
    connection_type = Column(String(50), default="ethernet")  # ethernet/fiber/wifi/virtual
    bandwidth_mbps = Column(Integer, nullable=True)
    metadata_ = Column("metadata", JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class FileSyncFolder(Base):
    __tablename__ = "filesync_folders"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False, unique=True)
    local_path = Column(String(1000), nullable=False)
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    hosts = Column(JSON, default=list)  # list of {host, path, port, username}
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class GitRepository(Base):
    __tablename__ = "git_repositories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    local_path = Column(String(1000), nullable=False)
    remote_url = Column(String(1000), nullable=True)
    branch = Column(String(200), default="main")
    username = Column(String(200), nullable=True)
    token = Column(Text, nullable=True)
    auto_pull = Column(Boolean, default=False)
    last_sync_at = Column(DateTime(timezone=True), nullable=True)
    status = Column(String(50), default="unknown")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    username = Column(String(200), nullable=True)
    action = Column(String(200), nullable=False)
    resource_type = Column(String(100), nullable=True)
    resource_id = Column(String(100), nullable=True)
    details = Column(JSON, nullable=True)
    ip_address = Column(String(50), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Note(Base):
    __tablename__ = "notes"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(500), nullable=True)
    content = Column(Text, nullable=True)
    category = Column(String(100), nullable=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
