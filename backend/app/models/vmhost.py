from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey, JSON, func
from sqlalchemy.orm import relationship
from app.core.database import Base


class VMHost(Base):
    __tablename__ = "vm_hosts"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    type = Column(String(50), nullable=True)           # server/vm/baremetal
    ip = Column(String(45), nullable=True)             # SSH IP (主要 IP)
    lan_address = Column(String(45), nullable=True)
    dmz_address = Column(String(45), nullable=True)
    wlan_address = Column(String(45), nullable=True)
    init_username = Column(String(150), nullable=True)
    init_password = Column(Text, nullable=True)        # 加密存储
    username = Column(String(150), nullable=True)
    password_encrypted = Column(Text, nullable=True)   # 加密存储
    os = Column(String(100), nullable=True)
    application = Column(String(200), nullable=True)
    location = Column(String(200), nullable=True)
    zone = Column(String(100), nullable=True)
    max_containers = Column(Integer, default=10)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    env_vars = Column(JSON, nullable=True)             # {key: value}
    setup_status = Column(String(50), default="pending")   # pending/running/done/failed
    ssh_status = Column(String(20), default="unknown")     # online/offline/unknown
    last_ssh_check = Column(DateTime(timezone=True), nullable=True)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    owner = relationship("User", foreign_keys=[owner_id])


class EnvVarTemplate(Base):
    __tablename__ = "env_var_templates"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), unique=True, nullable=False)
    description = Column(Text, nullable=True)
    variables = Column(JSON, nullable=True)            # [{key, value, description}]
    is_default = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
