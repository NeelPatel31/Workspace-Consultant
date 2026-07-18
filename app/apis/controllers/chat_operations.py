import asyncio
import json
import uuid
from collections.abc import AsyncGenerator

from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage

from app.agent_registry import get_deep_agent
from app.container_handlers.constants import AI_TOKEN_BATCH_SIZE
from app.apis.controllers.file_operations import InMemoryUpload, upload_session_files
from app.utils import (
    add_token,
    logger,
    mark_done,
    prompt_belongs_to_session,
    read_stream,
    register_prompt,
)

# Strong references to in-flight agent tasks so they are not garbage collected.
_background_tasks: set[asyncio.Task] = set()


def build_agent_query(user_query: str, uploaded_files: list[dict]) -> str:
    main_query = ""
    if uploaded_files:
        main_query += "<uploaded_files>\n"
        for file in uploaded_files:
            main_query += "  <file>\n"
            main_query += f"    <name>{file['file_name']}</name>\n"
            main_query += f"    <path>{file['container_path']}</path>\n"
            main_query += "  </file>\n"
        main_query += "</uploaded_files>\n"
    main_query += f"<user_query>\n{user_query}\n</user_query>\n"
    return main_query.strip()


async def _push(prompt_id: str, event: str, data: dict) -> None:
    payload = json.dumps({"event": event, "data": data})
    logger.debug(payload)
    await add_token(prompt_id, payload)


def _normalize_custom(payload) -> tuple[str, dict] | None:
    if not isinstance(payload, dict):
        return None

    kind = payload.get("kind")
    if kind == "tool.result":
        return "tool.result", {
            "id": payload.get("tool_call_id") or payload.get("id"),
            "name": payload.get("name"),
            "content": payload.get("content"),
            "status": payload.get("status", "success"),
        }
    if kind == "files.presented":
        return "files.presented", {"files": payload.get("files", [])}

    return None


def _ai_tool_call_event(message: AIMessage) -> dict:
    return {
        "text": message.content or None,
        "tool_calls": [
            {
                "id": tool_call["id"],
                "name": tool_call["name"],
                "args": tool_call["args"],
            }
            for tool_call in message.tool_calls
        ],
    }


class _TokenBatcher:
    def __init__(self, batch_size: int) -> None:
        self._batch_size = batch_size
        self._buffer: list[str] = []

    def add(self, text: str) -> str | None:
        self._buffer.append(text)
        if len(self._buffer) >= self._batch_size:
            return self.flush()
        return None

    def flush(self) -> str | None:
        if not self._buffer:
            return None
        combined = "".join(self._buffer)
        self._buffer.clear()
        return combined


async def start_chat(
    session_id: str,
    user_query: str,
    uploads: list[InMemoryUpload],
) -> str:
    """Handle a message request synchronously, then launch agent execution.

    File upload, query building, prompt registration and the initial
    ``upload.complete`` / ``user.message`` events all happen here so API 1 can
    surface success/failure. Only the agent invocation runs in a background task.
    """
    if not user_query.strip() and not uploads:
        raise ValueError("Either user_query or uploaded_files must be provided")

    uploaded_records = await upload_session_files(session_id, uploads)
    query = build_agent_query(user_query, uploaded_records)

    prompt_id = str(uuid.uuid4())
    await register_prompt(session_id, prompt_id)

    await _push(prompt_id, "upload.complete", {"files": uploaded_records})
    await _push(prompt_id, "user.message", {"text": user_query, "files": uploaded_records})

    task = asyncio.create_task(_run_agent(prompt_id, session_id, query))
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)

    return prompt_id


async def _run_agent(prompt_id: str, session_id: str, query: str) -> None:
    """Stream the agent's response into the Redis stream for ``prompt_id``."""
    try:
        agent = await get_deep_agent()
        config = {
            "configurable": {
                "thread_id": session_id
            }
        }
        hm = HumanMessage(content=query)
        logger.debug(hm.pretty_repr())
        input_state = {"messages": [hm]}

        token_batcher = _TokenBatcher(AI_TOKEN_BATCH_SIZE)

        async def _flush_token_batch() -> None:
            batched = token_batcher.flush()
            if batched:
                await _push(prompt_id, "ai.token", {"text": batched})

        async for chunk in agent.astream(
            input_state,
            config=config,
            stream_mode=["messages", "updates", "custom"],
        ):
            chunk_type = chunk[0]
            chunk_data = chunk[1]

            if chunk_type == "messages":
                token, _metadata = chunk_data
                if isinstance(token, AIMessageChunk):
                    if token.tool_call_chunks:
                        continue
                    text = token.text
                    if text:
                        batched = token_batcher.add(text)
                        if batched is not None:
                            await _push(prompt_id, "ai.token", {"text": batched})

            elif chunk_type == "updates":
                await _flush_token_batch()
                for _source, update in chunk_data.items():
                    if not isinstance(update, dict):
                        continue
                    messages = update.get("messages") or []
                    if not messages:
                        continue
                    message = messages[-1]
                    if isinstance(message, AIMessage) and message.tool_calls:
                        await _push(prompt_id, "ai.tool_call", _ai_tool_call_event(message))

            elif chunk_type == "custom":
                await _flush_token_batch()
                normalized = _normalize_custom(chunk_data)
                if normalized:
                    event_name, event_data = normalized
                    await _push(prompt_id, event_name, event_data)

        await _flush_token_batch()

        await _push(prompt_id, "stream.end", {})

    except Exception as exc:
        logger.error("Stream error: %s", exc)
        await _push(prompt_id, "error", {"message": str(exc)})
        await _push(prompt_id, "stream.end", {})
    finally:
        await mark_done(prompt_id)


async def stream_chat_events(
    session_id: str,
    prompt_id: str,
    start_id: str = "0-0",
    block_ms: int = 100,
) -> AsyncGenerator[str, None]:
    """Yield SSE lines pulled from the Redis stream for ``prompt_id``.

    Verifies the prompt belongs to the session before streaming.
    """
    if not await prompt_belongs_to_session(session_id, prompt_id):
        raise LookupError(
            f"prompt_id '{prompt_id}' does not belong to session '{session_id}'"
        )

    async for entry_id, token in read_stream(prompt_id, block_ms, start_id):
        payload = json.loads(token)
        yield f"data: {json.dumps({'id': entry_id, **payload})}\n\n"
