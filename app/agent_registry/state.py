from typing import Dict, Literal, NotRequired
from typing_extensions import TypedDict

from langchain.agents import AgentState

class Todo(TypedDict):
    content: str
    status: Literal["pending", "in_progress", "completed"]

class DeepAgentState(AgentState):
    todos: NotRequired[list[Todo]]
    presented_files: NotRequired[list[Dict[str, str]]]