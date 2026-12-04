# SupportMate AI — Backend (Phase 1 & Phase 2)

## Project Overview

SupportMate AI is an AI-powered customer support copilot designed to receive customer emails via Gmail, create and update support tickets, manage customer profiles and conversation threads, and provide dashboard metrics.

- **Phase 1** established the Python + FastAPI backend foundation (SQLite, SQLAlchemy 2.0 ORM models, Pydantic v2 schemas, layered repositories/services, Customer/Ticket/Message/Dashboard REST APIs, and `pytest` + `httpx` tests).
- **Phase 2 (Gmail Integration)** extends the backend with:
  - Google Gmail API integration (OAuth 2.0 read-only access)
  - Secure local OAuth token storage outside the database and excluded from Git
  - Email-to-ticket synchronization (creating customers/tickets for new threads, appending replies to existing Gmail threads, and skipping duplicate `gmail_message_id`s)
  - Sync history tracking and connection status APIs
  - Lightweight configurable background polling worker

*(AI response generation with Gemini/LangChain, Mem0 memory, and ChromaDB RAG will be implemented in later phases.)*

## Technology Stack

- **Python** 3.12
- **FastAPI** & **Uvicorn**
- **SQLite** & **SQLAlchemy 2.0**
- **Pydantic v2** & **pydantic-settings**
- **Google Gmail API**: `google-api-python-client`, `google-auth`, `google-auth-oauthlib`, `google-auth-httplib2`
- **pytest** & **HTTPX**

## Folder Structure

```text
Backend/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── dependencies.py
│   ├── api/
│   │   └── v1/
│   │       ├── router.py
│   │       └── endpoints/
│   │           ├── tickets.py
│   │           ├── customers.py
│   │           ├── messages.py
│   │           ├── dashboard.py
│   │           └── gmail.py
│   ├── core/
│   │   └── exceptions.py
│   ├── database/
│   │   ├── database.py
│   │   ├── models.py
│   │   └── repositories/
│   │       ├── ticket_repository.py
│   │       ├── customer_repository.py
│   │       ├── message_repository.py
│   │       └── gmail_repository.py
│   ├── integrations/
│   │   └── gmail_client.py
│   ├── schemas/
│   │   ├── ticket_schema.py
│   │   ├── customer_schema.py
│   │   ├── message_schema.py
│   │   └── gmail_schema.py
│   ├── services/
│   │   ├── ticket_service.py
│   │   ├── customer_service.py
│   │   ├── message_service.py
│   │   └── gmail_sync_service.py
│   └── workers/
│       └── gmail_sync_worker.py
├── tests/
│   ├── conftest.py
│   ├── test_tickets.py
│   ├── test_customers.py
│   ├── test_messages.py
│   ├── test_dashboard.py
│   ├── test_gmail_client.py
│   └── test_gmail_sync.py
├── requirements.txt
├── .env.example
└── README.md
```

## Installation Instructions

1. Navigate to the `Backend` directory:
   ```powershell
   cd Backend
   ```
2. Create and activate a virtual environment:
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```
3. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```

## Google Cloud & Gmail OAuth Setup

1. **Create a Google Cloud Project**
   - Go to the [Google Cloud Console](https://console.cloud.google.com/).
   - Create a new project (e.g., `SupportMate AI`) and select it.
2. **Enable the Gmail API**
   - Navigate to **APIs & Services → Library**.
   - Search for **Gmail API** and click **Enable**.
3. **Configure the OAuth Consent Screen**
   - Navigate to **APIs & Services → OAuth consent screen** (or **Google Auth platform**).
   - Choose **External** (for local testing with a test Gmail account) and fill in the required app name and support/developer contact email.
   - Under **Scopes**, add `https://www.googleapis.com/auth/gmail.readonly`.
   - Under **Test users**, add the dedicated test Gmail address you plan to connect.
4. **Create OAuth Credentials & Configure Redirect URI**
   - Navigate to **APIs & Services → Credentials → Create Credentials → OAuth client ID**.
   - Select **Web application**.
   - Under **Authorized redirect URIs**, add:
     `http://127.0.0.1:8000/api/v1/gmail/callback`
   - Copy the generated **Client ID** and **Client Secret**.

## Environment Setup

Copy `.env.example` to `.env` inside `Backend/`:

```powershell
Copy-Item .env.example .env
```

Set the variables in `Backend/.env`:

```env
APP_NAME=SupportMate AI
APP_VERSION=0.1.0
DEBUG=True
API_V1_PREFIX=/api/v1
DATABASE_URL=sqlite:///./supportmate.db
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173

GOOGLE_CLIENT_ID=your-google-client-id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=your-google-client-secret
GOOGLE_REDIRECT_URI=http://127.0.0.1:8000/api/v1/gmail/callback
GMAIL_TOKEN_PATH=./credentials/gmail_token.json
GMAIL_SEARCH_QUERY=in:inbox
GMAIL_MAX_RESULTS=20
GMAIL_SYNC_INTERVAL_SECONDS=60
GMAIL_BACKGROUND_SYNC_ENABLED=True
```

> **Security Note:** `.env`, `Backend/credentials/`, `*token*.json`, and `*.db` are excluded via `.gitignore`. OAuth access/refresh tokens are stored only in the local JSON token file (`GMAIL_TOKEN_PATH`), never in the database or API responses.

## How to Run the Backend

From the `Backend/` directory:

```powershell
.\venv\Scripts\uvicorn.exe app.main:app --reload
```

- API base URL: `http://127.0.0.1:8000/api/v1`
- Interactive Swagger docs: `http://127.0.0.1:8000/docs`
- Health check: `GET http://127.0.0.1:8000/health`

On startup, `init_db()` creates all tables in `supportmate.db` and automatically applies Phase 2 SQLite column additions (`gmail_message_id` and `gmail_thread_id` on `messages`) if upgrading an existing Phase 1 database.

## How to Connect Gmail Locally & Manually Sync Emails

1. Start the backend server (`uvicorn app.main:app --reload`).
2. Request the authorization URL:
   ```powershell
   Invoke-RestMethod http://127.0.0.1:8000/api/v1/gmail/auth-url
   ```
3. Open the returned `auth_url` in your browser, sign in with your test Gmail account, and approve read-only Gmail access.
4. Google redirects to `http://127.0.0.1:8000/api/v1/gmail/callback?code=...`, which exchanges the authorization code for tokens, stores them at `GMAIL_TOKEN_PATH`, and records the connected email.
5. Verify connection status:
   ```powershell
   Invoke-RestMethod http://127.0.0.1:8000/api/v1/gmail/status
   ```
6. Send a test email to that Gmail account, then trigger manual synchronization:
   ```powershell
   Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/v1/gmail/sync
   ```
   You can also pass a custom query and limit:
   ```powershell
   Invoke-RestMethod -Method Post -ContentType "application/json" `
     -Body '{"query": "in:inbox is:unread", "max_results": 10}' `
     http://127.0.0.1:8000/api/v1/gmail/sync
   ```
7. Inspect recent sync runs:
   ```powershell
   Invoke-RestMethod http://127.0.0.1:8000/api/v1/gmail/sync-history
   ```
8. Disconnect Gmail and remove stored credentials at any time:
   ```powershell
   Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/v1/gmail/disconnect
   ```

## API Endpoint Documentation

All resource endpoints are prefixed with `/api/v1`.

### Customers
- `POST /api/v1/customers` — Create a customer (`201 Created`, returns `409 Conflict` if email already exists)
- `GET /api/v1/customers?skip=0&limit=20` — List customers with pagination
- `GET /api/v1/customers/{customer_id}` — Get customer details
- `PATCH /api/v1/customers/{customer_id}` — Update customer details

### Tickets
- `POST /api/v1/tickets` — Create a ticket (`status` defaults to `open`, `priority` to `medium`, `source` to `manual`)
- `GET /api/v1/tickets?skip=0&limit=20&status=open` — List tickets with pagination and optional `status` filter (`open`, `pending`, `resolved`)
- `GET /api/v1/tickets/{ticket_id}` — Get ticket details including nested `customer` and `messages`
- `PATCH /api/v1/tickets/{ticket_id}` — Update ticket `status` or `priority`
- `DELETE /api/v1/tickets/{ticket_id}` — Delete a ticket (`204 No Content`, cascades to messages)

### Messages
- `POST /api/v1/tickets/{ticket_id}/messages` — Add a message (`sender_type`: `customer` or `support`) to a ticket
- `GET /api/v1/tickets/{ticket_id}/messages` — Get all messages for a ticket

### Dashboard
- `GET /api/v1/dashboard/stats` — Return `total_tickets`, `open_tickets`, `pending_tickets`, `resolved_tickets`, and `total_customers`

### Gmail Integration
- `GET /api/v1/gmail/auth-url` — Generate and return the Google OAuth authorization URL
- `GET /api/v1/gmail/callback` — Handle Google's OAuth callback and save credentials locally
- `GET /api/v1/gmail/status` — Return Gmail connection status, connected email, and last sync status
- `POST /api/v1/gmail/disconnect` — Disconnect Gmail and delete stored credentials
- `POST /api/v1/gmail/sync` — Manually trigger email synchronization and return counts
- `GET /api/v1/gmail/sync-history?limit=20` — Return recent synchronization history

### Knowledge Base (RAG)
- `POST /api/v1/knowledge/documents` — Upload a PDF/TXT/DOCX document (multipart `file`, max `MAX_UPLOAD_SIZE_MB`); processing runs in the background
- `GET /api/v1/knowledge/documents` — List knowledge documents with processing status, chunk count, and errors
- `GET /api/v1/knowledge/documents/{id}` — Get a single knowledge document
- `DELETE /api/v1/knowledge/documents/{id}` — Delete a document, its stored file, and its vector chunks (`204 No Content`)
- `POST /api/v1/knowledge/documents/{id}/reprocess` — Reprocess a document from its stored file
- `POST /api/v1/knowledge/retrieve` — Retrieve relevant chunks for a question (`question`, optional `top_k`, optional `document_id`); returns chunk text, source filename, page number, and similarity score

Processing pipeline: text extraction (PyMuPDF / python-docx / plain text) → whitespace cleanup → paragraph-aware chunking (`RAG_CHUNK_SIZE` / `RAG_CHUNK_OVERLAP`) → Gemini embeddings (`EMBEDDING_MODEL`) → persistent ChromaDB (`CHROMA_PERSIST_DIRECTORY`, collection `supportmate_knowledge`). Retrieval filters by `RAG_MIN_RELEVANCE_SCORE`.

**Note (this machine):** C: drive space was insufficient for the heavy RAG dependencies, so they are installed on the D: drive (`D:\SupportMateAIpy314` for `Backend/venv`, `D:\SupportMateAIpy312` for the root `.venv`) and exposed via a `supportmate_rag_deps.pth` file in each venv's `Lib/site-packages`. A normal `pip install -r requirements.txt` works on machines with enough disk space.

### AI Support Agent
- `POST /api/v1/ai/tickets/{ticket_id}/draft` — Generate an AI reply draft (intent classification, RAG policy retrieval, controlled tool calls, grounded reply). Returns draft + intent + sources + tool results.
- `GET /api/v1/ai/tickets/{ticket_id}/drafts` — List drafts for a ticket.
- `GET /api/v1/ai/drafts/{draft_id}` — Get a specific draft.
- `PATCH /api/v1/ai/drafts/{draft_id}` — Update draft `reply_text` (marks `edited`) and/or `status` (`pending_review`, `approved`, `rejected`, `edited`).
- `POST /api/v1/ai/drafts/{draft_id}/regenerate` — Generate a new draft from latest ticket context.

The agent uses Gemini (`GEMINI_MODEL`) for intent classification and reply drafting, the Phase 4 RAG service for policy retrieval, and whitelisted backend tools (`customer_lookup`, `ticket_lookup`, `order_lookup`, `refund_lookup`, `policy_retrieval`). Mock order/refund tables are seeded automatically for development. Drafts are never sent automatically.

- `POST /api/v1/ai/drafts/{id}/approve` — Approve a draft (records `approved_at`); only from `pending_review`/`edited`.
- `POST /api/v1/ai/drafts/{id}/reject` — Reject a draft with an optional `reason`.
- `POST /api/v1/ai/drafts/{id}/send` — Send an approved draft via Gmail into the original thread. Validates approval, thread, and recipient; atomically transitions to `sending`; records the sent message in the ticket; marks `sent` or `failed` (retryable).

Draft lifecycle: `pending_review` -> (`edited`) -> `approved` -> `sending` -> `sent` | `failed` (retryable) ; `rejected` is terminal for sending. Replies always go to the ticket customer's email in the original Gmail thread (`In-Reply-To`/`References` set from the last customer Gmail message). Nothing is sent without explicit human approval + confirmation.

**Note:** Gmail OAuth now requests the `gmail.send` scope in addition to `gmail.readonly` — reconnect Gmail once to grant send permission.


## How to Run Tests

Tests use an isolated temporary SQLite database and mocked Gmail API responses (no real Gmail credentials required).

From the `Backend/` directory:

```powershell
.\venv\Scripts\pytest.exe -v
```
