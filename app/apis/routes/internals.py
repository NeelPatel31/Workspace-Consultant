import time
import json
from fastapi import APIRouter
from fastapi.responses import Response, JSONResponse, StreamingResponse

from app.utils import logger, postgres_health, redis_health, add_token, read_stream
from app.validation_models import AddTokenRequest, ReadStreamRequest
from app.agent_registry import check_llm_health

internals_router = APIRouter(tags=["internals"])



@internals_router.get("/health")
async def health_check(response: Response):
    """
    Comprehensive health check endpoint.

    Checks the status of critical dependencies like RabbitMQ and Redis.

    Returns:
        dict: Health status of the service and its dependencies

    Status codes:
        200: All services are healthy
        503: One or more services are unhealthy
    """
    start_time = time.time()
    health_status = {
        "status": "healthy",
        "timestamp": start_time,
        "services": {
            "postgres": await postgres_health(),
            "redis": await redis_health(),
            "llm": await check_llm_health(),
        }
    }

    # Calculate response time
    health_status["response_time_ms"] = round((time.time() - start_time) * 1000, 2)

    is_healthy = all([
        health_status["services"]["redis"], 
        health_status["services"]["postgres"]["healthy"],
        health_status["services"]["llm"]
    ])

    health_status["status"] = "healthy" if is_healthy else "unhealthy"
    response.status_code = 200 if is_healthy else 503

    logger.info(f"Health check returned {health_status['status']} status: {health_status}")
    return health_status

@internals_router.post("/add-token")
async def add_tokens(request: AddTokenRequest):
    for i in range(min(request.count, 50)):
        token = f"token_{i}"
        await add_token(request.prompt_id, token)
    return JSONResponse(content={"message": "Token added successfully"})

@internals_router.post("/read-stream")
async def read_stream_func(request: ReadStreamRequest):
    async def generate():
        async for _id, token in read_stream(
            request.prompt_id, request.block_ms, request.start_id
        ):
            yield f"data: {json.dumps({'token': token, 'id': _id})}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")