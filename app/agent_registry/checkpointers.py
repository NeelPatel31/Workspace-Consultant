from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from app.utils import get_pool, logger

_checkpointer: AsyncPostgresSaver | None = None


async def get_checkpointer() -> AsyncPostgresSaver:
    global _checkpointer
    if _checkpointer is None:
        pool = await get_pool()
        _checkpointer = AsyncPostgresSaver(pool)
        await _checkpointer.setup()
        logger.info("Postgres checkpointer initialized")
    return _checkpointer
