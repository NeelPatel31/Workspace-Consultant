from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager


from app.apis import routes
from app.config import settings
from app.utils import connect_redis, close_redis, init_db, close_db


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

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for route in routes:
    app.include_router(route)