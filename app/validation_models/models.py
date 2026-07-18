from pydantic import BaseModel

class ChatRequest(BaseModel):
    thread_id: str
    user_query: str

class AddTokenRequest(BaseModel):
    prompt_id: str
    count: int

class ReadStreamRequest(BaseModel):
    prompt_id: str
    block_ms: int = 100
    start_id: str = "0-0"

class StreamEventsRequest(BaseModel):
    session_id: str
    prompt_id: str
    block_ms: int = 100
    start_id: str = "0-0"