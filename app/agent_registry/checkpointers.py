from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.checkpoint.memory import InMemorySaver 


from app.utils import get_pool, logger
from app.config import settings

_checkpointer: AsyncPostgresSaver | InMemorySaver | None = None


async def get_checkpointer() -> AsyncPostgresSaver | InMemorySaver:
    global _checkpointer
    if _checkpointer is None:
        if not settings.is_linux:
            _checkpointer = InMemorySaver()
            logger.info("InMemory checkpointer initialized")
        else:
            pool = await get_pool()
            _checkpointer = AsyncPostgresSaver(pool)
            await _checkpointer.setup()
            logger.info("Postgres checkpointer initialized")
    return _checkpointer
