import os
import sys
import uuid
from pathlib import Path

# Ensure the project root is importable when launched via `streamlit run`,
# which only puts the script's own directory on sys.path.

_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
print(f"Project root: {_PROJECT_ROOT}")
breakpoint()
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)


import streamlit as st

from streamlit_app.api_client import stream_graph
from streamlit_app.render import (
    format_tool_result_event,
    render_ai_text,
    render_ai_tool_call,
    render_chat_files,
    render_message,
    render_tool_result,
    render_user_message,
)

API_BASE = os.getenv("API_BASE", "http://localhost:4000")


def _init_state() -> None:
    if "session_id" not in st.session_state:
        st.session_state.session_id = str(uuid.uuid4())
    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "uploaded_documents" not in st.session_state:
        st.session_state.uploaded_documents = []
    if "shared_files" not in st.session_state:
        st.session_state.shared_files = []


def _new_session() -> None:
    st.session_state.session_id = str(uuid.uuid4())
    st.session_state.messages = []
    st.session_state.uploaded_documents = []
    st.session_state.shared_files = []


def main() -> None:
    st.set_page_config(page_title="Workspace AI", layout="wide")
    _init_state()

    col_title, col_action = st.columns([4, 1])
    with col_title:
        st.title("Workspace AI")
        st.caption(f"Session ID: {st.session_state.session_id}")
    with col_action:
        if st.button("New Session", use_container_width=True):
            _new_session()
            st.rerun()

    with st.sidebar:
        # with st.expander("Chat Files", expanded=True):
        st.header("Chat Files")
        render_chat_files(
            st.session_state.uploaded_documents,
            st.session_state.shared_files,
            API_BASE,
            st.session_state.session_id,
        )

    for message in st.session_state.messages:
        role = "user" if message["type"] == "user" else "assistant"
        with st.chat_message(role):
            render_message(message)

    prompt = st.chat_input(
        "Message Workspace AI",
        accept_file="multiple",
        file_type=None,
    )

    if not prompt:
        return

    user_text = prompt.text or ""
    attached_files = list(prompt.files or [])
    if not user_text.strip() and not attached_files:
        return

    user_message = {
        "type": "user",
        "text": user_text,
        "files": [
            {"file_name": f.name, "host_path": "", "container_path": ""}
            for f in attached_files
        ],
    }
    st.session_state.messages.append(user_message)

    with st.chat_message("user"):
        render_user_message(user_text, user_message["files"])

    turn_messages: list[dict] = []
    ai_text_buffer = ""

    with st.chat_message("assistant"):
        committed = st.container()
        streaming_tail = st.empty()

        def flush_ai_text() -> None:
            nonlocal ai_text_buffer
            if not ai_text_buffer:
                return
            msg = {"type": "ai_text", "content": ai_text_buffer}
            turn_messages.append(msg)
            ai_text_buffer = ""
            streaming_tail.empty()
            with committed:
                render_ai_text(msg["content"])

        try:
            for packet in stream_graph(
                API_BASE,
                st.session_state.session_id,
                user_text,
                attached_files,
            ):
                event = packet.get("event")
                data = packet.get("data", {})

                if event == "upload.complete":
                    for file in data.get("files", []):
                        if file not in st.session_state.uploaded_documents:
                            st.session_state.uploaded_documents.append(file)
                    if user_message["files"]:
                        user_message["files"] = data.get("files", user_message["files"])

                elif event == "user.message":
                    user_message["text"] = data.get("text", user_text)
                    user_message["files"] = data.get("files", [])

                elif event == "ai.tool_call":
                    flush_ai_text()

                    msg = {
                        "type": "ai_tool_call",
                        "text": data.get("text"),
                        "tool_calls": data.get("tool_calls", []),
                    }
                    turn_messages.append(msg)
                    with committed:
                        render_ai_tool_call(msg["text"], msg["tool_calls"])

                elif event == "tool.result":
                    flush_ai_text()

                    msg = format_tool_result_event(data)
                    turn_messages.append(msg)
                    with committed:
                        render_tool_result(msg)

                elif event == "ai.token":
                    ai_text_buffer += data.get("text", "")
                    streaming_tail.markdown(ai_text_buffer)

                elif event == "files.presented":
                    for file in data.get("files", []):
                        if file not in st.session_state.shared_files:
                            st.session_state.shared_files.append(file)

                elif event == "error":
                    st.error(data.get("message", "Unknown error"))

                elif event == "stream.end":
                    break

        except Exception as exc:
            st.error(str(exc))

        if ai_text_buffer:
            turn_messages.append({"type": "ai_text", "content": ai_text_buffer})

    st.session_state.messages.extend(turn_messages)
    st.rerun()


if __name__ == "__main__":
    main()
