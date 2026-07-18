from .chat import chat_router
from .internals import internals_router
from .stream import stream_router

routes = [
    chat_router,
    internals_router,
    stream_router,
]