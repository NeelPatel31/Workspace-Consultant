import json
from collections.abc import Iterator
from io import BytesIO
from typing import Any

import httpx

# Blocking read window (ms) the server uses when polling the Redis stream.
STREAM_BLOCK_MS = 1000


def stream_graph(
    api_base: str,
    session_id: str,
    user_query: str,
    files: list[Any] | None = None,
) -> Iterator[dict[str, Any]]:
    """Send a message, then stream its events from the Redis-backed API.

    Two-step flow:
      1. POST /stream-graph -> returns the prompt_id for this message.
      2. POST /stream-events (SSE) -> pulls the agent's events from Redis,
         tracking last_id so a dropped connection can resume where it left off.
    """
    base = api_base.rstrip("/")

    data = {"session_id": session_id, "user_query": user_query}
    multipart_files: list[tuple[str, tuple[str, BytesIO, str]]] = []

    for upload in files or []:
        name = getattr(upload, "name", None) or "upload"
        raw = upload.getvalue() if hasattr(upload, "getvalue") else upload.read()
        mime = getattr(upload, "type", None) or "application/octet-stream"
        multipart_files.append(("files", (name, BytesIO(raw), mime)))

    with httpx.Client(timeout=None) as client:
        send_response = client.post(
            f"{base}/stream-graph",
            data=data,
            files=multipart_files or None,
        )
        send_response.raise_for_status()
        prompt_id = send_response.json()["prompt_id"]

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
