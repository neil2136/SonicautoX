"""L2 集成共享 fixture：每用例独立 NullPool engine。

为什么不用全局 engine：全局 engine 的连接池会绑定首个使用者的 event loop，
pytest-asyncio 0.24 每用例一个新 loop，跨用例复用池化连接 → "Event loop is closed"。
每用例 NullPool engine 用完 dispose，彻底规避。
"""
from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings


@pytest.fixture
async def db_engine():
    eng = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    yield eng
    await eng.dispose()


@pytest.fixture
async def db_session_factory(db_engine):
    return async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture
async def db(db_session_factory):
    async with db_session_factory() as s:
        yield s


@pytest.fixture(autouse=True)
async def _bind_global_session_factory(monkeypatch, db_engine):
    """把产品代码内部的全局 AsyncSessionLocal 重绑定到本用例的 NullPool engine。

    产品代码（如 mcp_tools 的端点校验）函数内直接调全局 AsyncSessionLocal()，
    全局 engine 连接池绑定首个使用者的 loop，pytest-asyncio 每用例新 loop →
    跨用例复用即 "Event loop is closed"（IT-08b 单跑通过、全量失败即此因）。
    """
    factory = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)
    # from-import 在导入时已绑定到使用方模块命名空间，须 patch 使用方
    monkeypatch.setattr("app.core.mcp_tools.AsyncSessionLocal", factory)
