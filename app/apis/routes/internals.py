import time
from fastapi import APIRouter
from fastapi.responses import Response

from app.utils import logger, postgres_health, redis_health


internals_router = APIRouter()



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
        }
    }

    # Calculate response time
    health_status["response_time_ms"] = round((time.time() - start_time) * 1000, 2)

    st = health_status["services"]["redis"] and health_status["services"]["postgres"]["healthy"]
    health_status["status"] = "healthy" if st else "unhealthy"
    response.status_code = 200 if st else 503
    logger.info(f"Health check returned {health_status['status']} status: {health_status}")
    return health_status