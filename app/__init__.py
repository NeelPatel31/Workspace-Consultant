import time
import uuid
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from app.apis import routes
from app.config import settings
from app.utils import connect_redis, close_redis, init_db, close_db, trace_id_var, logger


@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect_redis()
    # Postgres is currently unused (in-memory checkpointer). Skip DB connection
    # so no psycopg pool is opened. Kept intact for when Postgres is re-enabled.
    # await init_db()
    yield
    await close_redis()
    # await close_db()



app = FastAPI(title="Workspace Consultant", lifespan=lifespan)


@app.middleware("http")
async def log_requests_middleware(request: Request, call_next):
    trace_id = f"G-{uuid.uuid4().hex[-8:]}"
    token = trace_id_var.set(trace_id)
    start_time = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Trace-ID"] = trace_id
        return response
    except Exception as e:
        status_code = 500
        raise e
    finally:
        process_time = time.perf_counter() - start_time
        logger.info(
            f"Endpoint: {request.url.path} | Type: {request.method} | "
            f"Time Taken: {process_time:.4f}s | Status Code: {status_code}"
        )
        trace_id_var.reset(token)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for route in routes:
    app.include_router(route)