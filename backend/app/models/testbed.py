from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey, JSON, Table, func
from sqlalchemy.orm import relationship
from app.core.database import Base

# M2M association tables (no ORM model, pure association)
testbed_nodes = Table(
    "testbed_nodes", Base.metadata,
    Column("testbed_id", Integer, ForeignKey("testbeds.id", ondelete="CASCADE"), primary_key=True),
    Column("node_id", Integer, ForeignKey("nodes.id", ondelete="CASCADE"), primary_key=True),
)

testbed_vmhosts = Table(
    "testbed_vmhosts", Base.metadata,
    Column("testbed_id", Integer, ForeignKey("testbeds.id", ondelete="CASCADE"), primary_key=True),
    Column("vm_host_id", Integer, ForeignKey("vm_hosts.id", ondelete="CASCADE"), primary_key=True),
)


class Testbed(Base):
    __tablename__ = "testbeds"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False, unique=True)
    description = Column(Text, nullable=True)
    status = Column(String(50), default="available")        # available/reserved/in-use
    testbed_type = Column(String(50), nullable=True)        # tz/vlan/physical/etc.
    visibility = Column(String(20), default="private")      # private/public
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reserved_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reserved_at = Column(DateTime(timezone=True), nullable=True)
    reserved_until = Column(DateTime(timezone=True), nullable=True)
    notes = Column(Text, nullable=True)
    env_vars = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    nodes = relationship("Node", secondary=testbed_nodes, lazy="selectin")
    vm_hosts = relationship("VMHost", secondary=testbed_vmhosts, lazy="selectin")
    containers = relationship("TestbedContainer", back_populates="testbed", lazy="selectin", cascade="all, delete-orphan")
    web_apps = relationship("TestbedWebApp", back_populates="testbed", lazy="selectin", cascade="all, delete-orphan")


class TestbedContainer(Base):
    __tablename__ = "testbed_containers"

    id = Column(Integer, primary_key=True, index=True)
    testbed_id = Column(Integer, ForeignKey("testbeds.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(200), nullable=False)
    image = Column(String(500), nullable=True)
    config = Column(JSON, nullable=True)
    env_vars = Column(JSON, nullable=True)

    testbed = relationship("Testbed", back_populates="containers")


class TestbedWebApp(Base):
    __tablename__ = "testbed_web_apps"

    id = Column(Integer, primary_key=True, index=True)
    testbed_id = Column(Integer, ForeignKey("testbeds.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(200), nullable=False)
    url = Column(String(500), nullable=True)
    description = Column(Text, nullable=True)

    testbed = relationship("Testbed", back_populates="web_apps")


class Lookup(Base):
    __tablename__ = "lookups"

    id = Column(Integer, primary_key=True, index=True)
    category = Column(String(100), nullable=False)   # zones/testbed_types/os_types/queues
    value = Column(String(200), nullable=False)
    label = Column(String(200), nullable=True)
    sort_order = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)
