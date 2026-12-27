## AI IT Support Resolution Agent

An AI-powered IT support assistant that uses company support documentation to understand IT issues, suggest resolutions, and execute selected troubleshooting steps.

## Live Demo

- **Frontend:** [Try the application](https://ai-it-support-resolution-agent-frontend.onrender.com)
- **Backend API:** [Backend service](https://ai-it-support-resolution-agent-project.onrender.com)
- **API Documentation:** [Swagger UI](https://ai-it-support-resolution-agent-project.onrender.com/docs)

*The application is hosted on Render's free tier, so the first request may take a little time while the backend starts up.*

## What It Does

The agent currently supports the following issue categories:

- VPN connectivity
- Password issues
- MFA
- Network / Firewall
- Outages
- Unknown issues

VPN and password issues have automated troubleshooting workflows. Other issue types are identified and forwarded for human support.

Some of the main features include:

- **RAG:** Retrieves relevant troubleshooting instructions from IT support SOPs.
- **Local embeddings:** Uses Sentence Transformers to generate embeddings without relying on an external embedding API.
- **Vector search:** Uses ChromaDB to find relevant support documentation.
- **LLM:** Uses Groq for issue understanding and response generation.
- **Tool execution:** Runs selected troubleshooting actions for supported issues.
- **Verification:** Checks the outcome before marking an issue as resolved.

## Troubleshooting Workflows

### VPN

The VPN workflow uses three tools:

- `check_vpn_status`
- `check_certificate`
- `restart_vpn`

The agent first checks the connection and certificate. If the required conditions are met, it attempts to restart the VPN and checks the connection again.

A ticket is marked resolved only after the connection is successfully verified.

### Password

The password workflow uses:

- `check_password_status`
- `reset_password`

A successful reset does not immediately mean the issue is resolved. The user must complete the login flow, which verifies whether the new password works.

## How the Agent Works

1. A user submits an IT issue through the React application.
2. FastAPI receives the request.
3. The agent identifies the issue category.
4. The RAG pipeline retrieves relevant information from the SOP knowledge base.
5. LangGraph manages the agent's workflow and tool execution.
6. The agent runs the appropriate troubleshooting steps for supported issues.
7. The result is verified before the ticket is marked resolved.
8. Issues without an available automated workflow are escalated.

## Architecture

```text
                User
                 |
                 v
        React / TypeScript
                 |
                 v
             FastAPI
                 |
                 v
          LangGraph Agent
            /         \
           v           v
      RAG Pipeline   Tool Workflows
           |           |
           v           v
        ChromaDB    VPN / Password
           |           Tools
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
| Backend | Python, FastAPI |
| Agent orchestration | LangGraph |
| LLM | Groq |
| Embeddings | Sentence Transformers |
| Vector database | ChromaDB |
| Knowledge base | IT support SOPs |
| Deployment | Render |

## Running Locally

### Prerequisites

- Python 3.10 or later
- Node.js and npm
- Git
- A Groq API key

### 1. Clone the repository

```bash
git clone https://github.com/srijani1212/ai-it-support-resolution-agent.git
cd ai-it-support-resolution-agent
```

### 2. Start the backend

Open a terminal and run:

```bash
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

If Sentence Transformers is not already included in the requirements:

```bash
pip install sentence-transformers
```

Create a `.env` file inside the `backend` directory:

```env
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-120b
```

Start the API:

```bash
uvicorn app.main:app --reload --port 8000
```

The backend documentation will be available at:

`http://localhost:8000/docs`

### 3. Start the frontend

Open a second terminal in the repository root:

```bash
npm install
npm run dev
```

Open the local URL displayed by Vite.

## Testing

Run the backend tests from the repository root:

```bash
python -m pytest backend/tests -v
```

If available, the project also includes:

```bash
python backend/tests/run_tests.py
```

## Current Limitations

- Automated remediation is currently available for VPN and password issues.
- MFA, network/firewall, outage, and unknown issues require human intervention.
- The troubleshooting tools are mock implementations and do not connect to an actual corporate IT environment.
- The project is a proof of concept, not a production IT support system.

ommitted to GitHub.
- Real enterprise integrations should include appropriate authentication, authorization, and audit controls.
