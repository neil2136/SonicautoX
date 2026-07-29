from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, JSON, UniqueConstraint, func
from app.core.database import Base


class FirewallEndpoint(Base):
    __tablename__ = "firewall_endpoints"

    id = Column(Integer, primary_key=True, index=True)
    platform = Column(String(50), nullable=False, default="Gen7")
    module = Column(String(100), nullable=False)
    method = Column(String(10), nullable=False)
    endpoint = Column(String(1000), nullable=False)
    request_body = Column(JSON, nullable=True)
    response_body = Column(JSON, nullable=True)
    status_code = Column(Integer, nullable=True)
    captured_at = Column(DateTime(timezone=True), server_default=func.now())
    notes = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    generated_yaml = Column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("platform", "method", "endpoint", name="uq_fw_platform_method_endpoint"),
    )
