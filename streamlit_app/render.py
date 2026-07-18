import json
from pathlib import Path
from typing import Any

import streamlit as st


def render_user_message(text: str, files: list[dict[str, str]]) -> None:
    if text.strip():
        st.markdown(text)
    if files:
        st.markdown("**Attached files:**")
        for file in files:
            st.markdown(
                f"- `{file['file_name']}` "
                f"(container: `{file['container_path']}`)"
            )


def render_ai_tool_call(text: str | None, tool_calls: list[dict[str, Any]]) -> None:
    if text:
        st.markdown(text)
    for tool_call in tool_calls:
        name = tool_call.get("name", "unknown")
        tool_call_id = tool_call.get("id", "unknown")
        with st.expander(f"tool call | {name} | {tool_call_id}", expanded=False):
            st.json(tool_call)


def render_tool_result(payload: dict[str, Any]) -> None:
    name = payload.get("name") or "unknown"
    tool_call_id = payload.get("id") or payload.get("tool_call_id") or "unknown"
    status = payload.get("status", "success")
    if status == "error":
        status_label = "❌ failed"
    else:
        status_label = "✅ success"
    with st.expander(
        f"ToolMessage | {name} | {tool_call_id} | {status_label}",
        expanded=False,
    ):
        st.json(payload)


def render_ai_text(content: str) -> None:
    if content.strip():
        st.markdown(content)


def render_chat_files(
    uploaded_documents: list[dict[str, str]],
    shared_files: list[dict[str, str]],
    api_base: str,
    session_id: str,
) -> None:
    st.subheader("Uploaded documents")
    if uploaded_documents:
        for file in uploaded_documents:
            with st.expander(label=f"{file['file_name']}", expanded=False):
                st.json({
                    "file_name": file["file_name"],
                    "host_path": file["host_path"],
                    "container_path": file["container_path"],
                })
       
    else:
        st.caption("No uploaded documents yet.")

    st.divider()
    st.subheader("Shared by agent")
    if shared_files:
        for file in shared_files:
            with st.expander(label=f"{file['file_name']}", expanded=False):
                st.json({
                    "file_name": file["file_name"],
                    "host_path": file["host_path"],
                    "container_path": file["container_path"],
                })
            host_path = Path(file["host_path"])
            if host_path.is_file():
                st.download_button(
                    label=f"Download {file['file_name']}",
                    data=host_path.read_bytes(),
                    file_name=file["file_name"],
                    key=f"dl-{file['container_path']}",
                )
            else:
                relative = f"output/{file['file_name']}"
                st.markdown(
                    f"[Download via API]({api_base}/files/download?"
                    f"session_id={session_id}&relative_path={relative})"
                )
    else:
        st.caption("No files shared by the agent yet.")


def render_message(message: dict[str, Any]) -> None:
    msg_type = message["type"]
    if msg_type == "user":
        render_user_message(message.get("text", ""), message.get("files", []))
    elif msg_type == "ai_tool_call":
        render_ai_tool_call(message.get("text"), message.get("tool_calls", []))
    elif msg_type == "tool_result":
        render_tool_result(message)
    elif msg_type == "ai_text":
        render_ai_text(message.get("content", ""))


def format_tool_result_event(data: dict[str, Any]) -> dict[str, Any]:
    return {"type": "tool_result", **data}
