import time
from fastapi import APIRouter
from fastapi.responses import Response
from langchain_core.messages import HumanMessage

from app.utils import logger, postgres_health, redis_health
from app.agent_registry import get_deep_agent
from app.validation_models import ChatRequest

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


@router.post("/chat")
async def chat(request: ChatRequest):
    agent = await get_deep_agent()
    config = {"configurable": {"thread_id": request.thread_id}}
    response = await agent.ainvoke({"messages": [HumanMessage(content=request.user_query)]}, config=config)
    return {
        "thread_id": request.thread_id,
        "response": response.get("messages", [])[-1].content,
    }