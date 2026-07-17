from collections.abc import AsyncGenerator

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import settings


class Base(DeclarativeBase):
    pass


# SQLAlchemy async engine and session
engine = create_async_engine(
    settings.postgres_async_url,
    echo=False,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
)

async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

_pool: AsyncConnectionPool | None = None


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def init_db() -> None:
    global _pool
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # AsyncPostgresSaver requires autocommit (for CREATE INDEX CONCURRENTLY)
    # and dict_row for migration/result lookups.
    _pool = AsyncConnectionPool(
        conninfo=settings.postgres_url,
        open=False,
        kwargs={
            "autocommit": True,
            "prepare_threshold": 0,
            "row_factory": dict_row,
        },
    )
    await _pool.open()


async def close_db() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None
    await engine.dispose()


async def get_pool() -> AsyncConnectionPool:
    if _pool is None:
        raise RuntimeError("Database pool is not initialized. Call init_db() first.")
    return _pool

from typing import Any


async def postgres_health() -> dict[str, Any]:
    """
    Check PostgreSQL connection health.
    """
    global _pool

    if _pool is None:
        return {
            "healthy": False,
            "status": "Database pool is not initialized",
        }

    try:
        async with _pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT 1;")
                await cur.fetchone()

        return {
            "healthy": True,
            "status": "PostgreSQL is healthy",
        }

    except Exception as exc:
        return {
            "healthy": False,
            "status": str(exc),
        }