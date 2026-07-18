from collections.abc import Awaitable, Callable

from langchain.agents.middleware import ToolCallRequest, AgentMiddleware, ModelRequest, ModelResponse
from langchain_core.messages import ToolMessage, SystemMessage
from langgraph.config import get_stream_writer
from langgraph.types import Command
from langchain.agents.middleware import SummarizationMiddleware, HumanInTheLoopMiddleware

from .llms import model
from app.utils import logger
from app.agent_registry.prompts import SEPERATOR, SKILL_USAGE_INSTRUCTIONS
from app.agent_registry.skills_helper import get_skills_xml

summarization_middleware = SummarizationMiddleware(
    model=model,
    trigger=[("fraction", 0.6), ("messages", 100)],
    keep=("messages", 20)
)

present_files_hitl_middleware = HumanInTheLoopMiddleware(
    interrupt_on={
        "present_files": {"allowed_decisions": ["approve", "edit", "reject"]},
    },
    description_prefix="The agent wants to present files to the user",
)

class SkillsMiddleware(AgentMiddleware):

    async def awrap_model_call(
            self,
            request: ModelRequest,
            handler: Callable[[ModelRequest], Awaitable[ModelResponse]],
    ) -> ModelResponse:
        CURRENTLY_AVAILABLE_SKILLS = get_skills_xml()
        if not CURRENTLY_AVAILABLE_SKILLS:
            return await handler(request)

        skill_addendum = SEPERATOR + SKILL_USAGE_INSTRUCTIONS.format(
            loaded_skills=CURRENTLY_AVAILABLE_SKILLS
        )
        new_content = list(request.system_message.content_blocks) + [
            {"type": "text", "text": skill_addendum}
        ]
        new_system_message = SystemMessage(content=new_content)
        return await handler(request.override(system_message=new_system_message))

    async def awrap_tool_call(
            self,
            request: ToolCallRequest,
            handler: Callable[[ToolCallRequest], Awaitable[ToolMessage | Command]],
    ) -> ToolMessage | Command:
        try:
            result = await handler(request)
            writer = get_stream_writer()
            message = result
            if isinstance(result, Command):
                messages = (result.update or {}).get("messages") or []
                message = messages[-1]

            logger.info("\n" + message.pretty_repr())
            kwargs = message.to_json()["kwargs"]
            writer({"kind": "tool.result", "name": request.tool_call["name"], **kwargs})
            return result
        except Exception as exc:
            logger.error("Tool failed: %s", exc)
            raise