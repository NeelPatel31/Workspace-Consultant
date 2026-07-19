import os
import queue
import sys
import threading
import uuid
from pathlib import Path

from dotenv import load_dotenv, find_dotenv
load_dotenv(find_dotenv())

_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

import streamlit as st

from streamlit_app.api_client import (
    cancel_graph,
    iter_stream_events,
    resume_graph,
    start_graph,
)
from streamlit_app.render import (
    format_tool_result_event,
    render_ai_text,
    render_chat_files,
    render_message,
)

API_BASE = os.getenv("API_BASE", "http://localhost:4000")
POLL_INTERVAL_SECONDS = 0.25


def _init_state() -> None:
    if "session_id" not in st.session_state:
        st.session_state.session_id = str(uuid.uuid4())
    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "uploaded_documents" not in st.session_state:
        st.session_state.uploaded_documents = []
    if "shared_files" not in st.session_state:
        st.session_state.shared_files = []
    if "active_run" not in st.session_state:
        st.session_state.active_run = None
    if "active_user" not in st.session_state:
        st.session_state.active_user = "User A"


def _get_active_token() -> str:
    active_user = st.session_state.get("active_user", "User A")
    if active_user == "User A":
        return os.getenv("USER_A_TOKEN", "token_a")
    return os.getenv("USER_B_TOKEN", "token_b")


def _new_session() -> None:
    st.session_state.session_id = str(uuid.uuid4())
    st.session_state.messages = []
    st.session_state.uploaded_documents = []
    st.session_state.shared_files = []
    st.session_state.active_run = None


def _consume_events(api_base: str, session_id: str, prompt_id: str, events: queue.Queue, token: str | None = None) -> None:
    """Read blocking SSE in a worker; Streamlit state is only changed on its thread."""
    try:
        for packet in iter_stream_events(api_base, session_id, prompt_id, token=token):
            events.put(packet)
    except Exception as exc:
        events.put({"event": "error", "data": {"message": str(exc)}})
        events.put({"event": "stream.end", "data": {}})


def _flush_ai_text(run: dict) -> None:
    text = run["ai_text_buffer"]
    if text:
        run["turn_messages"].append({"type": "ai_text", "content": text})
        run["ai_text_buffer"] = ""


def _apply_packet(run: dict, packet: dict) -> bool:
    """Apply an SSE packet. Returns True when the stream has ended."""
    event = packet.get("event")
    data = packet.get("data", {})

    if event == "upload.complete":
        for file in data.get("files", []):
            if file not in st.session_state.uploaded_documents:
                st.session_state.uploaded_documents.append(file)
        if run["user_message"]["files"]:
            run["user_message"]["files"] = data.get("files", run["user_message"]["files"])
    elif event == "user.message":
        run["user_message"]["text"] = data.get("text", run["user_message"]["text"])
        run["user_message"]["files"] = data.get("files", [])
    elif event == "ai.tool_call":
        _flush_ai_text(run)
        run["turn_messages"].append(
            {"type": "ai_tool_call", "text": data.get("text"), "tool_calls": data.get("tool_calls", [])}
        )
    elif event == "tool.result":
        _flush_ai_text(run)
        run["turn_messages"].append(format_tool_result_event(data))
    elif event == "ai.token":
        run["ai_text_buffer"] += data.get("text", "")
    elif event == "files.presented":
        for file in data.get("files", []):
            if file not in st.session_state.shared_files:
                st.session_state.shared_files.append(file)
    elif event == "interrupt.request":
        _flush_ai_text(run)
        run["interrupt"] = data
        run["awaiting_decision"] = True
    elif event == "error":
        run["error"] = data.get("message", "Unknown error")
    elif event == "stream.end":
        _flush_ai_text(run)
        return True
    return False


@st.fragment(run_every=POLL_INTERVAL_SECONDS)
def _render_active_run() -> None:
    run = st.session_state.active_run
    if run is None:
        return

    ended = False
    while True:
        try:
            packet = run["events"].get_nowait()
        except queue.Empty:
            break
        ended = _apply_packet(run, packet) or ended

    if run["awaiting_decision"]:
        # Leave the auto-refreshing fragment and re-run the whole app so the
        # human-in-the-loop decision widgets render in a stable (non-polling)
        # context where typing/edits aren't reset every poll interval.
        st.rerun()

    with st.chat_message("assistant"):
        if run["error"]:
            st.error(run["error"])

        if not ended and not run["cancel_requested"]:
            if st.button("End", key=f"end-{run['prompt_id']}"):
                try:
                    cancel_graph(API_BASE, st.session_state.session_id, token=_get_active_token())
                    run["cancel_requested"] = True
                except Exception as exc:
                    st.error(f"Could not stop generation: {exc}")
        elif run["cancel_requested"]:
            st.caption("Stopping generation…")

        for message in run["turn_messages"]:
            render_message(message)
        if run["ai_text_buffer"]:
            render_ai_text(run["ai_text_buffer"])

    if ended:
        st.session_state.messages.extend(run["turn_messages"])
        st.session_state.active_run = None
        st.rerun()


def _submit_decisions(run: dict, decisions: list[dict]) -> None:
    """Send the reviewer's decisions and hand control back to the poller."""
    try:
        resume_graph(
            API_BASE,
            st.session_state.session_id,
            run["prompt_id"],
            decisions,
            token=_get_active_token(),
        )
    except Exception as exc:
        st.error(f"Could not submit decision: {exc}")
        return

    run["awaiting_decision"] = False
    run["interrupt"] = None
    st.rerun()


def _render_decision_ui() -> None:
    """Render the human-in-the-loop review for pending ``present_files`` calls.

    Only the ``paths`` argument is editable; the tool description is shown as
    read-only context. The reviewer can approve (optionally with edited paths)
    or reject the whole batch.
    """
    run = st.session_state.active_run
    interrupt = run["interrupt"] or {}
    action_requests = interrupt.get("action_requests", [])

    with st.chat_message("assistant"):
        for message in run["turn_messages"]:
            render_message(message)

        st.warning("The agent wants to present files. Review the paths before continuing.")

        edited_actions: list[dict] = []
        for idx, action in enumerate(action_requests):
            args = action.get("arguments", action.get("args", {})) or {}
            description = args.get("description", "")
            original_paths = args.get("paths", []) or []

            if description:
                st.caption(f"Reason: {description}")

            edited_text = st.text_area(
                "Files to present (one path per line)",
                value="\n".join(original_paths),
                key=f"hitl-paths-{run['prompt_id']}-{idx}",
                height=120,
            )
            new_paths = [line.strip() for line in edited_text.splitlines() if line.strip()]
            edited_actions.append(
                {
                    "name": action.get("name", "present_files"),
                    "description": description,
                    "original_paths": original_paths,
                    "new_paths": new_paths,
                }
            )

        reject_message = st.text_input(
            "Rejection feedback (optional)",
            key=f"hitl-reject-{run['prompt_id']}",
        )

        approve_col, reject_col = st.columns(2)
        with approve_col:
            if st.button("Approve", key=f"hitl-approve-{run['prompt_id']}", type="primary"):
                decisions = []
                for action in edited_actions:
                    if action["new_paths"] != action["original_paths"]:
                        decisions.append(
                            {
                                "type": "edit",
                                "edited_action": {
                                    "name": action["name"],
                                    "args": {
                                        "paths": action["new_paths"],
                                        "description": action["description"],
                                    },
                                },
                            }
                        )
                    else:
                        decisions.append({"type": "approve"})
                _submit_decisions(run, decisions)
        with reject_col:
            if st.button("Reject", key=f"hitl-reject-btn-{run['prompt_id']}"):
                message = reject_message.strip() or "User rejected presenting these files."
                decisions = [
                    {"type": "reject", "message": message} for _ in edited_actions
                ]
                _submit_decisions(run, decisions)


def _start_run(user_text: str, attached_files: list) -> None:
    user_message = {
        "type": "user",
        "text": user_text,
        "files": [{"file_name": f.name, "host_path": "", "container_path": ""} for f in attached_files],
    }
    token = _get_active_token()
    prompt_id = start_graph(API_BASE, st.session_state.session_id, user_text, attached_files, token=token)
    events: queue.Queue = queue.Queue()
    worker = threading.Thread(
        target=_consume_events,
        args=(API_BASE, st.session_state.session_id, prompt_id, events, token),
        daemon=True,
    )
    st.session_state.messages.append(user_message)
    st.session_state.active_run = {
        "prompt_id": prompt_id,
        "events": events,
        "worker": worker,
        "user_message": user_message,
        "turn_messages": [],
        "ai_text_buffer": "",
        "error": None,
        "cancel_requested": False,
        "awaiting_decision": False,
        "interrupt": None,
    }
    worker.start()


def main() -> None:
    st.set_page_config(page_title="Workspace AI", layout="wide")
    _init_state()

    col_title, col_action = st.columns([4, 1])
    with col_title:
        st.title("Workspace AI")
        st.caption(f"Session ID: {st.session_state.session_id}")
    with col_action:
        if st.button("New Session", use_container_width=True, disabled=st.session_state.active_run is not None):
            _new_session()
            st.rerun()

    with st.sidebar:
        st.header("Authentication")
        selected_user = st.selectbox(
            "Select User Profile",
            options=["User A", "User B"],
            index=0 if st.session_state.active_user == "User A" else 1,
            key="active_user_select",
        )
        if selected_user != st.session_state.active_user:
            st.session_state.active_user = selected_user
            st.rerun()
            
        token = _get_active_token()
        st.caption(f"Authenticated: **{selected_user}**")
        st.caption(f"Token: `{token}`")
        st.divider()

        st.header("Chat Files")
        render_chat_files(
            st.session_state.uploaded_documents,
            st.session_state.shared_files,
            api_base=API_BASE,
            session_id=st.session_state.session_id,
            token=token,
        )

    for message in st.session_state.messages:
        role = "user" if message["type"] == "user" else "assistant"
        with st.chat_message(role):
            render_message(message)

    active = st.session_state.active_run
    prompt = st.chat_input(
        "Message Workspace AI",
        accept_file="multiple",
        file_type=None,
        disabled=active is not None,
    )

    if prompt:
        user_text = prompt.text or ""
        attached_files = list(prompt.files or [])
        if user_text.strip() or attached_files:
            try:
                _start_run(user_text, attached_files)
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    if st.session_state.active_run is not None:
        if st.session_state.active_run.get("awaiting_decision"):
            _render_decision_ui()
        else:
            _render_active_run()


if __name__ == "__main__":
    main()
