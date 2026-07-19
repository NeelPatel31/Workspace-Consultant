from pydantic import BaseModel, Field

class ChatRequest(BaseModel):
    thread_id: str = Field(..., description="The thread ID of the chat")
    user_query: str = Field(..., description="The user's query")

class AddTokenRequest(BaseModel):
    prompt_id: str = Field(..., description="The prompt ID of the chat")
    count: int = Field(..., description="The number of tokens to add")

class ReadStreamRequest(BaseModel):
    prompt_id: str = Field(..., description="The prompt ID of the chat")
    block_ms: int = Field(default=100, description="The block size in milliseconds")
    start_id: str = Field(default="0-0", description="The start ID of the chat")

class StreamEventsRequest(BaseModel):
    session_id: str = Field(..., description="The session ID of the chat")
    prompt_id: str = Field(..., description="The prompt ID of the chat")
    block_ms: int = Field(default=100, description="The block size in milliseconds")
    start_id: str = Field(default="0-0", description="The start ID of the chat")

class ResumeGraphRequest(BaseModel):
    session_id: str = Field(..., description="The session ID of the chat")
    prompt_id: str = Field(..., description="The prompt ID of the chat")
    # One decision per pending action, in order. Each item mirrors LangGraph's
    # HITL resume schema, e.g.
    #   {"type": "approve"}
    #   {"type": "edit", "edited_action": {"name": "present_files", "args": {...}}}
    #   {"type": "reject", "message": "..."}
    decisions: list[dict] = Field(..., description="The decisions of the chat")