from .chat import chat_router
from .internals import internals_router

routes = [
    chat_router,
    internals_router,
]