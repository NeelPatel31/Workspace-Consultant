from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, Depends, Security, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from app.container_handlers.session_paths import SessionPaths
from app.apis.controllers.chat_operations import (
    ActiveRunError,
    cancel_chat,
    get_chat_status,
    resume_chat,
    start_chat,
    stream_chat_events,
)
from app.apis.controllers.file_operations import InMemoryUpload
from app.utils import logger, get_session_owner, set_session_owner
from app.validation_models import ResumeGraphRequest, StreamEventsRequest
from app.config import settings

stream_router = APIRouter(tags=["stream"])

security = HTTPBearer()

async def get_current_user(credentials: HTTPAuthorizationCredentials = Security(security)) -> str:
    token = credentials.credentials
    user_a_token = settings.USER_A_TOKEN
    user_b_token = settings.USER_B_TOKEN
    
    user_tokens = {
        user_a_token: "user_a",
        user_b_token: "user_b",
    }
    
    if token not in user_tokens:
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing authentication token",
        )
    return user_tokens[token]

async def verify_session_owner(
    request: Request,
    current_user: str = Depends(get_current_user)
) -> str:
    session_id = None
    
    # 1. Path parameters
    if "session_id" in request.path_params:
        session_id = request.path_params["session_id"]
    # 2. Query parameters
    elif "session_id" in request.query_params:
        session_id = request.query_params["session_id"]
    else:
        # Check body/form content
        content_type = request.headers.get("content-type", "")
        if "application/json" in content_type:
            try:
                body = await request.json()
                if isinstance(body, dict):
                    session_id = body.get("session_id")
            except Exception:
                pass
        elif "multipart/form-data" in content_type or "application/x-www-form-urlencoded" in content_type:
            try:
                form = await request.form()
                session_id = form.get("session_id")
            except Exception:
                pass

    if not session_id:
        return current_user

    owner = await get_session_owner(session_id)
    if owner is None:
        await set_session_owner(session_id, current_user)
    elif owner != current_user:
        raise HTTPException(
            status_code=404,
            detail="Session not found"
        )
    
    return current_user


@stream_router.post("/stream-graph")
async def stream_graph_endpoint(
    session_id: str = Form(...),
    user_query: str = Form(""),
    files: list[UploadFile] = File(default=[]),
    current_user: str = Depends(verify_session_owner),
):
    """API 1: accept a message request, run upload synchronously, return prompt_id.

    Agent execution is launched in a background asyncio task; its output is
    pushed into the Redis stream for the returned prompt_id.
    """
    uploads = [
        InMemoryUpload(
            filename=f.filename or "upload",
            content=await f.read(),
            content_type=f.content_type or "application/octet-stream",
        )
        for f in files
    ]

    try:
        prompt_id = await start_chat(session_id, user_query, uploads)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ActiveRunError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Failed to start chat: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return JSONResponse(content={"prompt_id": prompt_id})


@stream_router.post("/stream-events")
async def stream_events_endpoint(
    request: StreamEventsRequest,
    current_user: str = Depends(verify_session_owner),
):
    """API 2: stream the agent's events from Redis for a given prompt_id.

    Verifies the prompt_id belongs to the session before streaming.
    """
    events = stream_chat_events(
        request.session_id,
        request.prompt_id,
        request.start_id,
        request.block_ms,
    )

    try:
        first_line = await events.__anext__()
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except StopAsyncIteration:
        async def _empty():
            if False:
                yield ""

        return StreamingResponse(_empty(), media_type="text/event-stream")

    async def generate():
        yield first_line
        async for line in events:
            yield line

    return StreamingResponse(generate(), media_type="text/event-stream")


@stream_router.post("/resume-graph")
async def resume_graph_endpoint(
    request: ResumeGraphRequest,
    current_user: str = Depends(verify_session_owner),
):
    """Resume a human-in-the-loop interrupt with the reviewer's decisions.

    The run continues on the same prompt_id / stream, so the client keeps
    reading events from its existing connection.
    """
    try:
        await resume_chat(request.session_id, request.prompt_id, request.decisions)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ActiveRunError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Failed to resume chat: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return JSONResponse(content={"prompt_id": request.prompt_id, "status": "resumed"})


@stream_router.get("/thread-status/{session_id}")
async def thread_status(
    session_id: str,
    current_user: str = Depends(verify_session_owner),
):
    status = await get_chat_status(session_id)
    if status is None:
        raise HTTPException(status_code=404, detail="Generation not found")
    return JSONResponse(content={"session_id": session_id, "status": status})


@stream_router.post("/thread-cancel/{session_id}")
async def cancel_thread(
    session_id: str,
    current_user: str = Depends(verify_session_owner),
):
    try:
        status, cancelled = await cancel_chat(session_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    if not cancelled:
        return JSONResponse(
            content={
                "session_id": session_id,
                "status": status,
                "cancelled": False,
                "message": "Generation is complete and cannot be stopped.",
            }
        )

    return JSONResponse(
        content={"session_id": session_id, "status": status, "cancelled": True}
    )


@stream_router.get("/files/download")
async def download_file(
    session_id: str,
    relative_path: str,
    current_user: str = Depends(verify_session_owner),
):
    if not relative_path.startswith(("uploads/", "output/")):
        raise HTTPException(status_code=400, detail="Invalid path")

    paths = SessionPaths.create(session_id)
    try:
        file_path = paths.resolve_host_path(relative_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="File not found")

    return FileResponse(path=file_path, filename=Path(relative_path).name)
