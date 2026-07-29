from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey, JSON, func
from sqlalchemy.orm import relationship
from app.core.database import Base


class NodeTemplate(Base):
    __tablename__ = "node_templates"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False)
    node_type = Column(String(50), nullable=False)  # firewall/switch/router/server
    description = Column(Text, nullable=True)
    schema_definition = Column(JSON, nullable=True)  # field definitions for this type (legacy)
    template_data = Column(JSON, nullable=True)       # field definitions [{name, type, label, required, default}]
    is_default = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    nodes = relationship("Node", back_populates="template")


class Node(Base):
    __tablename__ = "nodes"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    node_type = Column(String(50), nullable=False)
    template_id = Column(Integer, ForeignKey("node_templates.id"), nullable=True)
    ip_address = Column(String(45), nullable=True)
    port = Column(Integer, default=22)
    username = Column(String(150), nullable=True)
    password = Column(Text, nullable=True)          # encrypted
    enable_password = Column(Text, nullable=True)   # encrypted
    ssh_key = Column(Text, nullable=True)           # encrypted
    extra_data = Column(JSON, nullable=True)        # vendor-specific fields
    is_active = Column(Boolean, default=True)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Phase 3 extended fields
    platform = Column(JSON, nullable=True)                    # ["asa", "ftd"] etc.
    physical = Column(Boolean, default=False)
    interfaces = Column(JSON, nullable=True)                  # [{name, ip, description}]
    custom_fields = Column(JSON, nullable=True)
    env_vars = Column(JSON, nullable=True)
    env_var_template_id = Column(Integer, ForeignKey("env_var_templates.id"), nullable=True)
    model = Column(String(200), nullable=True)                # device model
    serial_number = Column(String(200), nullable=True)
    asset_tag = Column(String(200), nullable=True)
    reservation_status = Column(String(50), default="available")  # available/reserved/in-use
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    reserved_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    reserved_at = Column(DateTime(timezone=True), nullable=True)
    reserved_until = Column(DateTime(timezone=True), nullable=True)
    reservation_notes = Column(Text, nullable=True)
    topology_metadata = Column(JSON, nullable=True)
    port_ip = Column(String(45), nullable=True)               # management port IP
    ssh_username = Column(String(150), nullable=True)
    ssh_password = Column(Text, nullable=True)                # encrypted
    location = Column(String(200), nullable=True)
    firmware = Column(String(200), nullable=True)

    template = relationship("NodeTemplate", back_populates="nodes")
