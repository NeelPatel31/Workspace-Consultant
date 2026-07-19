from fastapi import APIRouter
from langchain_core.messages import HumanMessage

from app.agent_registry import get_deep_agent
from app.validation_models import ChatRequest
from app.utils import logger, get_trace_id

chat_router = APIRouter(tags=["chat"])



@chat_router.post("/chat")
async def chat(request: ChatRequest):
    agent = await get_deep_agent()
    config = {
        "configurable": {"thread_id": request.thread_id},
        "metadata": {"trace_id": get_trace_id()},
    }
    response = await agent.ainvoke({"messages": [HumanMessage(content=request.user_query)]}, config=config)
    return {
        "thread_id": request.thread_id,
        "response": response.get("messages", [])[-1].content,
    }