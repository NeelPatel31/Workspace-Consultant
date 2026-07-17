from langchain.agents import create_agent

from .middlewares import summarization_middleware
from .state import DeepAgentState
from .tools import (
    write_todos,
    read_todos,
)
from .prompts import MAIN_AGENT_INSTRUCTION, TODO_INSTRUCTION, SEPERATOR
from .llms import model
from .checkpointers import get_checkpointer

all_tools = [
    write_todos,
    read_todos,
]

INSTRUCTION = (
    MAIN_AGENT_INSTRUCTION
    + SEPERATOR
    + TODO_INSTRUCTION
)


_deep_agent = None

async def get_deep_agent():
    global _deep_agent
    if _deep_agent is None:
        checkpointer = await get_checkpointer()
        _deep_agent = create_agent(
            model=model,
            tools=all_tools,
            system_prompt=INSTRUCTION,
            state_schema=DeepAgentState,
            checkpointer=checkpointer,
            middleware=[summarization_middleware],
        )
    return _deep_agent