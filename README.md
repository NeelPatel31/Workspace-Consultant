# The Workspace Consultant: AI-Powered Office Document Engineer

The **Workspace Consultant** is a secure, deployable, and highly isolated AI agent system built on FastAPI, LangGraph, and Docker/Bubblewrap. It operates within a secure multi-user sandbox to automate complex document processing, Excel spreadsheet design, PDF reporting, and PowerPoint presentations.

The system is designed for complete, production-grade security, featuring durable state checkpointing to PostgreSQL, asynchronous SSE (Server-Sent Events) progress streaming over Redis, and strict human-in-the-loop validation for all workspace deliverables.

---

## 1. System Architecture

Below is the conceptual layout of the Workspace Consultant architecture, depicting the security boundaries and data flow between the user, the FastAPI backend, and the restricted Docker sandbox container:

```
+-------------------------------------------------------+
|                    Client Layer                       |
|  - Streamlit Frontend (Port 8501)                     |
|  - Direct API Clients (HTTP / Event Streams)          |
+---------------------------+---------------------------+
                            |
           Bearer Auth Token| (token_a / token_b)
                            v
+-------------------------------------------------------+
|                 FastAPI Backend Service               |
|                       (Port 4000)                     |
|                                                       |
|   +--------------------+     +---------------------+  |
|   |   APIs & Routes    |     |   LangGraph Agent   |  |
|   | - /stream-graph    |<--->|   - State Engine    |  |
|   | - /stream-events   |     |   - Tool Registry   |  |
|   | - /resume-graph    |     +----------+----------+  |
|   | - /files/download  |                |             |
|   +---------+----------+                |             |
+-------------|---------------------------|-------------+
              |                           |
              | (SSE Events via           | (Postgres State Checkpoints)
              |  Redis Streams)           v
              |                +---------------------+
              v                | PostgreSQL Database |
   +---------------------+     |     (Port 5432)     |
   | Redis Cache/Streams |     +---------------------+
   |     (Port 6379)     |
   +---------------------+
              ^
              | (Exec Commands & File Sync)
              v
+-------------------------------------------------------+
|               Isolated Docker Sandbox                 |
|                                                       |
|   +-----------------------------------------------+   |
|   |            Bubblewrap (bwrap) Shell           |   |
|   |  - Restricted User: agent (UID 1000)          |   |
|   |  - Read-Only System: /usr, /lib, /etc         |   |
|   |                                               |   |
|   |  +-----------------------------------------+  |   |
|   |  |        Virtual Workspace: /workspace    |  |   |
|   |  |                                         |  |   |
|   |  |  - uploads/    (Read-Only Session Data) |  |   |
|   |  |  - scratchpad/ (Read-Write Scratchpad)  |  |   |
|   |  |  - output/     (Read-Write Deliverables)|  |   |
|   |  |  - skills/     (Read-Only Domain Skills)|  |   |
|   |  +-----------------------------------------+  |   |
|   +-----------------------------------------------+   |
+-------------------------------------------------------+
```

### Core Architecture Components:

1. **FastAPI Backend (Port 4000)**: Serves a typed API surface, validates Bearer tokens, manages session ownership, and orchestrates the agent's execution tasks.
2. **LangGraph Agent Engine**: Executes a stateful compiled graph with automatic PostgreSQL persistence. The state includes user query messages, a dynamically updated `todos` list, and `presented_files`.
3. **Redis & SSE Streaming**: The agent runs inside an asynchronous background task. Progress updates are pushed to a Redis stream for the active `prompt_id` and served to clients via Server-Sent Events (SSE). Re-attaching to a running thread is natively supported without disrupting the agent.
4. **Isolated Docker Sandbox**: A separate Docker container (`sandbox`) that does not share access with the host filesystem. Commands are executed inside this container using `docker exec`.
5. **Bubblewrap (bwrap) Jail**: Inside the sandbox container, the agent's shell is wrapped in a Bubblewrap namespace. This enforces a virtual `/workspace` root and shields the container's core filesystem.

---

## 2. Chosen Domain & Agent Skills

We chose **Office Document Automation & Report Engineering** as the primary domain. In enterprise settings, AI agents are frequently asked to clean raw data, generate spreadsheets, compile PDFs, and design slide decks. 

To enable this safely, the system utilizes a **Progressive Skill Loading** model. Skills are pre-seeded in `sandbox_data/default_skills/` and exposed to the agent on-demand:

*   **`xlsx` Skill**: Restructured to clean messy data files, write complex formulas, map charts, and output structured Excel reports using `pandas` and `openpyxl`.
*   **`pdf` Skill**: Uses `pymupdf` (fitz) and `pdfplumber` to inspect, parse, and verify PDF text, structures, and forms.
*   **`docx` Skill**: Generates and formats Word documents with proper paragraph formatting, margins, and headers using `python-docx`.
*   **`pptx` Skill**: Assembles presentations, templates, speaker notes, and structures slide layouts using `python-pptx`.

### Workspace Directories

Inside the sandboxed `/workspace`:
*   `uploads/` (Read-only): Holds source files uploaded by the user during a session.
*   `scratchpad/` (Read-write): The default working directory for writing Python scripts, intermediate work, and scratch data.
*   `output/` (Read-write): Holds final files ready for delivery.
*   `skills/` (Read-only): Houses the manuals, guidelines (`SKILL.md`), and bundled scripts for loaded skills.

---

## 3. Setup & Running the Application

You can spin up the entire application stack (PostgreSQL, Redis, Sandbox Container, FastAPI Backend, and Streamlit Frontend) in under 10 minutes.

### Prerequisites
*   Docker & Docker Compose installed on your host system.
*   An Azure OpenAI subscription or configuration details for the LLM.

### Steps to Run

1.  **Clone the Repository**:
    ```bash
    git clone <repository-url>
    cd Workspace-Consultant
    ```

2.  **Configure Environment Variables**:
    Copy the example configuration file:
    ```bash
    cp .env.example .env
    ```
    Open `.env` and fill in your Azure OpenAI configuration details:
    ```env
    AZURE_OPENAI_API_KEY=your_api_key
    AZURE_OPENAI_MODEL_NAME=your_model_name
    AZURE_OPENAI_API_VERSION=2024-02-01
    AZURE_OPENAI_API_ENDPOINT=https://your-endpoint.openai.azure.com/
    ```
    *Note: Seed tokens for user authentication (`USER_A_TOKEN="token_a"` and `USER_B_TOKEN="token_b"`) are preconfigured.*

3.  **Bring Up the Services**:
    Run the following command to build and launch the services:
    ```bash
    docker compose up --build
    ```
    This launches:
    *   **Postgres DB** on port `5432`
    *   **Redis** on port `6379`
    *   **FastAPI Backend** on port `4000`
    *   **Streamlit Frontend** on port `8501`
    *   **Sandbox Container** running in the background

4.  **Access the Application**:
    Open your browser and navigate to `http://localhost:8501`. Enter one of the authentication tokens (e.g. `token_a`) to access the dashboard.

---

## 4. Running the Tests

The codebase includes a comprehensive suite of unit tests verifying the sandbox manager, command validation logic, and agent tools.

### Option A: Run Tests Locally (Using `uv`)
Ensure you have `uv` installed, then run:
```bash
uv run python -m unittest discover -s tests
```

### Option B: Run Tests inside the Container
You can also run tests inside the backend container to ensure identical environment conditions:
```bash
docker exec -it fastapi_backend python -m unittest discover -s tests
```

---

## 5. API Reference & Authentication

All API endpoints are protected and require a Bearer token:
`Authorization: Bearer <user_token>`

### Seed Tokens
*   `token_a` (Resolves to `user_a`)
*   `token_b` (Resolves to `user_b`)

### Core Endpoints

*   **Health Check**: `GET /health`
    *   Checks PostgreSQL database, Redis connection, and LLM reachability.
*   **Start Chat & Run**: `POST /stream-graph`
    *   Accepts `session_id`, `user_query`, and optional files (`multipart/form-data`).
    *   Launches the agent background run and returns a `prompt_id`.
*   **SSE Stream Events**: `POST /stream-events`
    *   Accepts `session_id` and `prompt_id`.
    *   Streams progress tokens (`ai.token`), tool execution results (`tool.result`), files presented (`files.presented`), and human-in-the-loop requests (`interrupt.request`).
*   **Resume Decision**: `POST /resume-graph`
    *   Accepts `session_id`, `prompt_id`, and a list of `decisions` (approve, edit, or reject).
    *   Resumes a paused run.
*   **Download Artifact**: `GET /files/download`
    *   Downloads files under `uploads/` or `output/` for the authenticated session owner.
