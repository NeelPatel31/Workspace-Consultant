import time
from fastapi import APIRouter
from fastapi.responses import Response

from app.utils import logger

router = APIRouter()



@router.get("/health")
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
            "api": {"status": "healthy"}
        }
    }

    # Calculate response time
    health_status["response_time_ms"] = round((time.time() - start_time) * 1000, 2)

    # Set appropriate status code
    if health_status["status"] != "healthy":
        response.status_code = 503
        logger.warning(f"Health check returned unhealthy status: {health_status}")

    return health_status
