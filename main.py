import asyncio
import selectors
import sys

import uvicorn
from app import app, settings


async def _serve() -> None:
    config = uvicorn.Config(
        app,
        host=settings.APP_HOST,
        port=settings.APP_PORT,
        # Use the already-running loop (required for SelectorEventLoop on Windows).
        loop="none",
    )
    server = uvicorn.Server(config)
    await server.serve()


def _selector_loop_factory() -> asyncio.AbstractEventLoop:
    return asyncio.SelectorEventLoop(selectors.SelectSelector())


if __name__ == "__main__":
    # if sys.platform == "win32":
    #     # Psycopg async cannot use Windows' default ProactorEventLoop.
    #     asyncio.run(_serve(), loop_factory=_selector_loop_factory)
    # else:
    uvicorn.run(app, host=settings.APP_HOST, port=settings.APP_PORT)
