from app.utils.custom_logger import get_logger, trace_id_var, get_trace_id

logger = get_logger(__name__)

from app.utils.db_utils import get_db, init_db, close_db, get_pool, postgres_health
from app.utils.redis_utils import (
    add_token,
    close_redis,
    connect_redis,
    get_thread_status,
    mark_done,
    prompt_belongs_to_session,
    read_stream,
    redis_health,
    register_prompt,
    set_thread_status,
    stream_exists,
    get_session_owner,
    set_session_owner,
)

__all__ = [
    "logger",
    "trace_id_var",
    "get_trace_id",
    "get_db",
    "init_db",
    "close_db",
    "get_pool",
    "postgres_health",
    "redis_health",
    "connect_redis",
    "close_redis",
    "add_token",
    "mark_done",
    "stream_exists",
    "read_stream",
    "register_prompt",
    "prompt_belongs_to_session",
    "get_thread_status",
    "set_thread_status",
    "get_session_owner",
    "set_session_owner",
]
