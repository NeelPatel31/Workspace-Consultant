import json
from collections.abc import Iterator
from io import BytesIO
from typing import Any

import httpx

# Blocking read window (ms) the server uses when polling the Redis stream.
STREAM_BLOCK_MS = 1000


def start_graph(
    api_base: str,
    session_id: str,
    user_query: str,
    files: list[Any] | None = None,
    token: str | None = None,
) -> str:
    """Start a graph run and return its Redis stream identifier."""
    base = api_base.rstrip("/")

    data = {"session_id": session_id, "user_query": user_query}
    multipart_files: list[tuple[str, tuple[str, BytesIO, str]]] = []

    for upload in files or []:
        name = getattr(upload, "name", None) or "upload"
        raw = upload.getvalue() if hasattr(upload, "getvalue") else upload.read()
        mime = getattr(upload, "type", None) or "application/octet-stream"
        multipart_files.append(("files", (name, BytesIO(raw), mime)))

    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    with httpx.Client(timeout=None) as client:
        response = client.post(
            f"{base}/stream-graph", data=data, files=multipart_files or None, headers=headers
        )
        response.raise_for_status()
        return response.json()["prompt_id"]


def iter_stream_events(
    api_base: str,
    session_id: str,
    prompt_id: str,
    token: str | None = None,
) -> Iterator[dict[str, Any]]:
    """Read SSE packets for an already-started graph run."""
    base = api_base.rstrip("/")
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    with httpx.Client(timeout=None) as client:

        last_id = "0-0"
        ended = False

        while not ended:
            payload = {
                "session_id": session_id,
                "prompt_id": prompt_id,
                "start_id": last_id,
                "block_ms": STREAM_BLOCK_MS,
            }
            with client.stream(
                "POST",
                f"{base}/stream-events",
                json=payload,
                headers=headers,
            ) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if not line.startswith("data: "):
                        continue
                    packet = json.loads(line[6:])
                    entry_id = packet.get("id")
                    if entry_id:
                        last_id = entry_id
                    yield packet
                    if packet.get("event") == "stream.end":
                        ended = True
                        break


def resume_graph(
    api_base: str,
    session_id: str,
    prompt_id: str,
    decisions: list[dict[str, Any]],
    token: str | None = None,
) -> dict[str, Any]:
    """Resume a paused human-in-the-loop run with the reviewer's decisions."""
    payload = {
        "session_id": session_id,
        "prompt_id": prompt_id,
        "decisions": decisions,
    }
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    with httpx.Client(timeout=None) as client:
        response = client.post(f"{api_base.rstrip('/')}/resume-graph", json=payload, headers=headers)
        response.raise_for_status()
        return response.json()


def cancel_graph(api_base: str, session_id: str, token: str | None = None) -> dict[str, Any]:
    """Request cancellation of the active generation for a session."""
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    with httpx.Client(timeout=None) as client:
        response = client.post(f"{api_base.rstrip('/')}/thread-cancel/{session_id}", headers=headers)
        response.raise_for_status()
        return response.json()


def stream_graph(
    api_base: str,
    session_id: str,
    user_query: str,
    files: list[Any] | None = None,
    token: str | None = None,
) -> Iterator[dict[str, Any]]:
    """Backward-compatible convenience wrapper for synchronous consumers."""
    prompt_id = start_graph(api_base, session_id, user_query, files, token=token)
    yield from iter_stream_events(api_base, session_id, prompt_id, token=token)


def download_file(
    api_base: str,
    session_id: str,
    relative_path: str,
    token: str | None = None,
) -> bytes:
    """Download a file from the server."""
    base = api_base.rstrip("/")
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    params = {
        "session_id": session_id,
        "relative_path": relative_path,
    }
    with httpx.Client(timeout=None) as client:
        response = client.get(
            f"{base}/files/download",
            params=params,
            headers=headers,
        )
        response.raise_for_status()
        return response.content

