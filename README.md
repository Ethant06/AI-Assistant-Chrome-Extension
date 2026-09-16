# PagePilot

PagePilot is a personal AI knowledge assistant for the web. Save useful
articles and notes to a private library, then ask questions that are answered
from your saved content. A Chrome extension can also summarize or answer
questions about the page you are currently viewing.

## What you can do

- Create an account and use the same knowledge base from the web app and
  Chrome extension.
- Paste text into the Library or save the current browser page.
- See documents move through `Processing`, `Ready`, or `Failed` states.
- Ask questions across your saved documents and receive streamed answers with
  source citations.
- Ask or summarize the current tab without saving it first.
- Reopen or delete previous conversations.
- Rename, copy the source link for, or delete saved documents.
- Switch between light and dark themes.

## How it works

```mermaid
flowchart LR
    Browser[Next.js web app] --> API[FastAPI API]
    Extension[Chrome extension] --> API
    API --> DB[(PostgreSQL + pgvector)]
    API --> OpenAI[OpenAI embeddings + GPT-4o]
```

When a document is saved, PagePilot:

1. Splits its text into overlapping chunks.
2. Creates a vector embedding for each chunk.
3. Stores the text and vectors in PostgreSQL with pgvector.
4. Embeds a user's question and retrieves the most semantically similar
   chunks.
5. Sends only that retrieved context to GPT-4o and streams the answer back.

Saved-library chat is persistent and includes citations. The extension's
instant page chat is temporary: it processes the current page in memory and
does not save it unless the user explicitly chooses **Save to knowledge
base**.

## Technology

- **Frontend:** Next.js 16, React 19, TypeScript, Tailwind CSS 4, shadcn/ui
- **Backend:** FastAPI, SQLAlchemy, Pydantic, Alembic
- **AI:** OpenAI GPT-4o and `text-embedding-3-small`
- **Data:** PostgreSQL 16 with pgvector
- **Extension:** Chrome Manifest V3, JavaScript, HTML, CSS
- **Infrastructure:** Docker Compose, Railway, Vercel
- **Authentication:** expiring JWTs; httpOnly cookies for the web app and
  Bearer tokens stored in Chrome extension storage

## Try it locally

### Prerequisites

- Docker Desktop with Docker Compose
- Node.js 20 or newer
- An OpenAI API key
- Google Chrome (to try the extension)

### 1. Configure the project

Clone the repository and enter it:

```bash
git clone https://github.com/Ethant06/AI-Assistant-Chrome-Extension.git
cd AI-Assistant-Chrome-Extension
```

Copy the example environment files:

```powershell
Copy-Item .env.example .env
Copy-Item backend/.env.example backend/.env
```

On macOS or Linux:

```bash
cp .env.example .env
cp backend/.env.example backend/.env
```

Edit `backend/.env` and set:

```dotenv
AUTH_SECRET_KEY=replace-with-a-long-random-value
AUTH_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
OPENAI_API_KEY=replace-with-your-openai-key
ENVIRONMENT=development
```

Do not commit either `.env` file. They are ignored by Git.

### 2. Start PostgreSQL and FastAPI

From the repository root:

```bash
docker compose up -d --build
```

Docker starts:

- pgvector-enabled PostgreSQL on host port `5433`
- FastAPI on `http://127.0.0.1:8000`
- Alembic migrations automatically before the API starts

Check the services:

```bash
docker compose ps
docker compose logs -f backend
```

The API health check is available at
`http://127.0.0.1:8000/health`, and interactive API documentation is
available at `http://127.0.0.1:8000/docs`.

### 3. Start the web app

In another terminal:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`, register an account, and sign in.

### 4. Load the Chrome extension

1. Open `chrome://extensions`.
2. Enable **Developer mode**.
3. Select **Load unpacked**.
4. Choose this repository's `extension` directory.
5. Pin PagePilot to the toolbar.
6. Open a normal webpage, open PagePilot, and sign in with the account you
   created in the web app.

The current extension build is configured for the local API at
`http://127.0.0.1:8000`.


## Run individual services

To stop all containers:

```bash
docker compose down
```

To stop them and delete the local database volume:

```bash
docker compose down -v
```

The second command permanently deletes local PagePilot database data.

To run only PostgreSQL in Docker and FastAPI from a Python virtual
environment:

```bash
docker compose up -d db
cd backend
python -m venv .venv
```

Activate the environment:

```powershell
.\.venv\Scripts\Activate.ps1
```

or on macOS/Linux:

```bash
source .venv/bin/activate
```

Then:

```bash
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

`backend/.env.example` points local Python processes to Docker PostgreSQL on
`127.0.0.1:5433`.

## Production configuration

The frontend is designed for Vercel and the API/database for Railway.

- Set `NEXT_PUBLIC_API_URL` in Vercel to the public Railway API origin,
  without a trailing slash.
- Set `DATABASE_URL`, `AUTH_SECRET_KEY`, `AUTH_ALGORITHM`,
  `ACCESS_TOKEN_EXPIRE_MINUTES`, `OPENAI_API_KEY`, and
  `ENVIRONMENT=production` in Railway.
- Use a PostgreSQL service with pgvector installed and enabled.
- Never expose `OPENAI_API_KEY`, database credentials, or the JWT signing key
  in frontend environment variables.

The Chrome extension still requires its API origin and `host_permissions` to
be changed before distributing a production build.

## Current limitations

- The Chrome extension UI is the initial plain HTML/CSS/JavaScript version
  and targets the local API.
- Instant page chat rejects pages over 50,000 characters.
- The web Settings page is a placeholder.
- Document creation currently accepts pasted text or text extracted from the
  current browser page; direct PDF/file upload is not implemented.
- Automated test coverage and formal RAG accuracy evaluation are not yet
  included.

## Developer documentation

Implementation details, completed milestones, important constants, known
technical debt, and the development roadmap are tracked in
[DEVELOPMENT.md](DEVELOPMENT.md).