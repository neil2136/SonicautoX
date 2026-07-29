from sqlalchemy import Column, Integer, String, Text, DateTime
from sqlalchemy.sql import func
from app.core.database import Base


class ContainerSyntax(Base):
    __tablename__ = "container_syntax"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    syntax = Column(Text, nullable=True)
    created_by = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
