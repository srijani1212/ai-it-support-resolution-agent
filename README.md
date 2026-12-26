# AI IT Support Resolution Agent

An AI-powered IT support assistant that helps diagnose common IT issues, retrieve relevant support procedures, and perform selected remediation steps through controlled tools.

## Features

- **Retrieval-Augmented Generation (RAG):** Retrieves relevant information from IT support SOPs before generating a response.
- **Local embeddings:** Uses Sentence Transformers to create embeddings locally.
- **Vector search:** Uses ChromaDB to store and retrieve relevant SOP content.
- **LLM reasoning:** Uses Groq to power issue understanding and response generation.
- **Tool-based resolution:** Supports automated VPN and password-related workflows.
- **Verification:** Checks whether a remediation step succeeded before reporting the issue as resolved.
- **Escalation:** Escalates issue types that do not currently have an automated remediation workflow.

## Supported Issue Categories

The agent can classify requests into these categories:

1. VPN
2. Password
3. MFA
4. Network / Firewall
5. Outage
6. Unknown

Automated remediation is currently implemented for VPN and password issues. MFA, network/firewall, outage, and unknown issues are routed for escalation rather than being presented as automatically resolved.

## Automated Tools

### VPN workflow

The VPN workflow uses these tools:

- `check_vpn_status`
- `check_certificate`
- `restart_vpn`

The agent checks the VPN status and certificate, attempts the appropriate remediation, and verifies the result. The VPN connection is not shown as connected merely because the user opened the application; it changes only after the resolution workflow is run and the result is verified.

### Password workflow

The password workflow uses:

- `check_password_status`
- `reset_password`

A password reset remains pending until the login flow verifies that the user can log in. The separate `mock_login` flow is used for this verification.

## How It Works

1. The user describes an IT issue in the React frontend.
2. The FastAPI backend receives the request.
3. The agent identifies the issue category.
4. The RAG pipeline searches the SOP knowledge base for relevant guidance.
5. LangGraph coordinates the reasoning and tool workflow.
6. For supported issues, the agent calls the relevant tools.
7. The workflow checks the outcome before reporting success.
8. Issues without an implemented automated workflow are escalated.

## Architecture

```text
                 User
                  |
                  v
          React / TypeScript UI
                  |
                  v
             FastAPI API
                  |
                  v
          LangGraph Agent
             /       \
            v         v
       RAG Pipeline  Tool Workflows
            |         |
            v         v
       ChromaDB    VPN / Password
            |         Tools
            v
   Sentence Transformers
                  |
                  v
             Groq LLM
```

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | React, TypeScript |
| Backend API | FastAPI |
| Agent workflow | LangGraph |
| LLM provider | Groq |
| Embeddings | Sentence Transformers |
| Vector database | ChromaDB |
| Knowledge source | IT support SOP documents |

## Project Structure

The repository is organized into frontend and backend components. The backend contains the API, agent workflow, RAG implementation, and support tools. The frontend contains the user interface.

```text
project-root/
├── backend/
│   ├── app/
│   └── tests/
├── frontend/
└── README.md
```

The exact file layout may differ depending on the current repository version.

## Prerequisites

Install the following before running the project:

- Python 3.10 or later
- Node.js and npm
- Git
- A Groq API key

## Setup

### 1. Clone the repository

```bash
git clone <YOUR_GITHUB_REPOSITORY_URL>
cd <YOUR_REPOSITORY_FOLDER>
```

### 2. Set up the backend

Open a terminal in the backend directory:

```bash
cd backend
```

Create and activate a virtual environment:

```bash
python -m venv venv
venv\Scripts\activate
```

Install the dependencies:

```bash
pip install -r requirements.txt
pip install sentence-transformers
```

If `sentence-transformers` is already listed in `requirements.txt`, the second installation command is not necessary.

Create a `.env` file in the backend directory and add your Groq configuration:

```env
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-120b
```

Replace `your_groq_api_key` with your own API key. Do not commit the `.env` file or expose your API key publicly.

Start the backend:

```bash
uvicorn app.main:app --reload --port 8000
```

### 3. Set up the frontend

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the local URL printed by the frontend development server.

## API

The backend exposes API routes for health checks, ticket handling, login verification, password changes, VPN testing, and environment controls.

Commonly used routes in the project include:

- `/health`
- `/tickets`
- `/login`
- `/change-password`
- `/test-vpn`
- `/environment`
- `/environment/reset`

Some routes may also be available under an `/api` prefix, depending on how the router is registered in the current version.

For the exact request and response formats, refer to the route definitions in the backend source code.

## Running Tests

From the repository root, run the test command supported by the project:

```bash
python -m pytest backend/tests -v
```

If the repository includes the test runner script, you can also run:

```bash
python backend/tests/run_tests.py
```

## Current Scope and Limitations

- VPN and password issues have automated tool workflows.
- MFA, network/firewall, outage, and unknown issues can be identified, but do not currently have automated remediation workflows.
- The support tools are mock/demo implementations and are not connected to a real corporate IT environment.
- The login flow is used to verify the password-reset outcome.
- The project is a proof of concept and should not be used to make changes to production IT systems.

## Future Improvements

- Integrate with real IT service-management platforms.
- Add authenticated access and role-based permissions.
- Expand automated workflows for additional issue categories.
- Add monitoring, audit logs, and richer evaluation of agent responses.
- Improve the SOP ingestion and document-management workflow.

## Security

- Keep API keys in environment variables.
- Do not commit `.env` files or secrets to GitHub.
- Use mock tools for demonstrations; connect real enterprise systems only with appropriate authentication, authorization, logging, and approval controls.
