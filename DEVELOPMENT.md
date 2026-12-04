# PagePilot Development Baseline

This document records what is implemented, how the major systems work, and
what remains to be built. Update it when behavior, architecture, deployment,
or project priorities change.

> Last reviewed against the codebase: September 2026  
> Configuration names are documented here; secret values must remain in
> ignored environment files or deployment dashboards.

## Product scope

PagePilot is a multi-client retrieval-augmented generation (RAG) application:

- A **Next.js web app** manages a document library and persistent chats.
- A **Chrome Manifest V3 extension** asks questions about, summarizes, and
  saves the active page.
- A **FastAPI API** handles authentication, ingestion, vector retrieval,
  streaming generation, and persistence.
- **PostgreSQL + pgvector** stores application data and 1,536-dimensional
  embeddings.

The central product promise is that users can build a private knowledge base
from web content and receive answers grounded in that content.

## Current architecture

```mermaid
flowchart TB
    subgraph Clients
        Web[Next.js / React web app]
        Ext[Chrome MV3 popup]
    end

    Web -->|httpOnly JWT cookie| API[FastAPI]
    Ext -->|Bearer JWT| API

    API --> Auth[Auth service]
    API --> Ingest[Ingestion pipeline]
    API --> RAG[RAG chat]
    API --> Instant[Instant page chat]

    Ingest --> OpenAI[OpenAI API]
    RAG --> OpenAI
    Instant --> OpenAI

    Auth --> DB[(PostgreSQL + pgvector)]
    Ingest --> DB
    RAG --> DB

    API -->|SSE document events| Web
```

### Repository layout

```text
backend/
  alembic/                 database migrations
  app/
    dependencies/          authentication dependency
    models/                SQLAlchemy models
    routers/               auth, documents, and chat endpoints
    schemas/               Pydantic request/response models
    services/              ingestion, retrieval, generation, live events
  Dockerfile
  requirements.txt

frontend/
  app/
    (auth)/                 login and registration
    (dashboard)/            chat, library, and settings
    backend/documents/      SSE forwarding route
    components/             feature and shadcn/ui components
    lib/                    typed API client and utilities
    types/                  frontend API contracts

extension/
  manifest.json
  popup.html
  popup.css
  popup.js

docker/
  postgres/init.sql         enables the vector extension

docker-compose.yml          local PostgreSQL + API stack
```

## Completed functionality

### Accounts and authentication

- [x] Register users with unique email addresses.
- [x] Hash passwords with `pwdlib`'s recommended password hash.
- [x] Issue expiring JWTs containing user email and ID.
- [x] Authenticate the web app with an httpOnly cookie.
- [x] Use `Secure` and `SameSite=None` for the production web cookie;
  development uses `SameSite=Lax`.
- [x] Authenticate the extension with a Bearer JWT returned by
  `/auth/login/token`.
- [x] Store the extension token in `chrome.storage.local`.
- [x] Accept either cookie or Bearer authentication in one backend
  dependency.
- [x] Scope document and conversation queries by authenticated user ID.
- [x] Clear expired extension sessions after a `401`.
- [x] Protect web dashboard routes by checking `/auth/me`.

### Knowledge library

- [x] Create documents from pasted text.
- [x] Save extracted active-page content from the extension.
- [x] Store title, optional source URL, raw text, word count, chunk count,
  creation time, and processing status.
- [x] Display document cards with excerpt, source hostname, date, and status.
- [x] Rename and delete documents.
- [x] Cascade document deletion to its chunks.
- [x] Paginate the documents API, newest first.
- [x] Expose `processing`, `ready`, and `failed` lifecycle states.
- [x] Wait for ingestion before completing web and extension save flows.
- [x] Push document create/update/delete events through SSE.
- [x] Poll the visible Library every 2 seconds as a fallback.
- [x] Ignore citations whose source chunk was deleted.

### Ingestion pipeline

- [x] Split content near sentence, paragraph, or word boundaries.
- [x] Guarantee that the chunk cursor advances to avoid infinite loops.
- [x] Add overlap between adjacent chunks to preserve nearby context.
- [x] Batch embeddings instead of making one request per chunk.
- [x] Store OpenAI embeddings in a pgvector `Vector(1536)` column.
- [x] Run blocking ingestion in a worker thread so the API event loop remains
  responsive.
- [x] Continue after an individual embedding batch fails.
- [x] Mark a document `ready` only when at least one embedding is stored.
- [x] Mark empty or completely failed ingestion as `failed`.
- [x] Broadcast the final ingestion status to an open Library.

### Persistent RAG chat

- [x] Embed each user question.
- [x] Retrieve the authenticated user's ready chunks by pgvector cosine
  distance (`<=>`).
- [x] Feed retrieved chunks to GPT-4o as labeled source context.
- [x] Stream generated text to the browser as it arrives.
- [x] Avoid an OpenAI generation request when no chunks exist.
- [x] Persist conversations, user messages, assistant messages, and citations.
- [x] Deduplicate citations so multiple chunks from one document create one
  source entry.
- [x] Continue an existing conversation after verifying ownership.
- [x] Derive the conversation title from the first question (maximum 100
  characters plus an ellipsis).
- [x] List recent conversations and reopen or delete a conversation.
- [x] Refresh the sidebar after creating a conversation.

### Instant active-page chat

- [x] Extract visible page text with `chrome.scripting.executeScript`.
- [x] Remove scripts, styles, navigation, forms, iframes, SVGs, and other
  noisy/private elements before extraction.
- [x] Ask an arbitrary question about the current page without persistence.
- [x] Summarize a page using a predefined prompt.
- [x] Chunk and embed page content, rank chunks in memory with cosine
  similarity, and discard the data after answering.
- [x] Stream the answer into the extension popup.
- [x] Reject pages that are too long for instant chat.
- [x] Warn before saving URLs likely to contain sensitive information.
- [x] Disable page actions when Chrome cannot read the active tab.

### Web interface

- [x] Responsive dashboard with sidebar/navigation.
- [x] Login and registration flows.
- [x] Streaming chat with optimistic user and assistant messages.
- [x] Source links below saved conversations.
- [x] Recent-conversation sidebar.
- [x] New-chat session reset behavior.
- [x] Library loading, empty, error, success, and processing states.
- [x] Add-document dialog with validation and live word count.
- [x] Rename/delete actions with feedback toasts.
- [x] Light/dark theme support.
- [ ] Settings functionality (page currently says “Coming soon”).

### Infrastructure and deployment

- [x] PostgreSQL 16 with pgvector in Docker Compose.
- [x] Persistent local Postgres volume.
- [x] Database health check and API startup dependency.
- [x] FastAPI Docker image based on Python 3.13 slim.
- [x] Automatic `alembic upgrade head` before containerized API startup.
- [x] Uvicorn proxy-header support for hosted HTTPS.
- [x] Public `/health` endpoint.
- [x] Alembic migrations for the current schema.
- [x] `CREATE EXTENSION IF NOT EXISTS vector` in database initialization and
  the initial migration.
- [x] Backend deployment target: Railway.
- [x] Frontend deployment target: Vercel.
- [x] Local and deployed-origin CORS handling, including Chrome extensions.

## Important implementation constants

These are implementation measurements, not product performance claims.

- **Embedding model:** `text-embedding-3-small`
- **Embedding dimensions:** 1,536
- **Generation model:** `gpt-4o`
- **Chunk size / overlap:** 1,000 / 150 characters
- **Embedding batch size:** 64 chunks
- **Saved-chat retrieval:** top 4 chunks
- **Instant-chat retrieval:** top 4 chunks
- **Instant page limit:** 50,000 characters
- **Minimum pasted content:** 50 characters
- **Document list page size:** 10
- **Save readiness timeout / interval:** 120 seconds / 1 second
- **Library fallback refresh:** 2 seconds
- **SSE keepalive:** 15 seconds
- **Default JWT lifetime:** 30 minutes

Important distinction: batching up to 64 chunks can reduce embedding request
count by **up to 64×** compared with one request per chunk. This is a
request-count bound, not a measured 64× latency or cost improvement.

## Data model

### `User`

- Unique email and hashed password.
- Owns documents and conversations.

### `Document`

- Raw content and display metadata.
- Lifecycle status: `processing`, `ready`, or `failed`.
- Owns many `DocumentChunk` rows, deleted by cascade.

### `DocumentChunk`

- Chunk text, order index, and `Vector(1536)` embedding.
- Belongs to one document.

### `Conversation`

- User-owned chat thread with a derived title.
- Owns ordered messages.

### `Message`

- User or assistant role, content, timestamp.
- Assistant messages may own source references.

### `MessageSource`

- Connects an assistant message to a retrieved chunk.
- `chunk_id` becomes null if its source document is deleted, preserving
  historical message text without returning a broken citation.

## API baseline

All routes except `/health`, registration, and login require a valid cookie or
Bearer token.

### Authentication

- `POST /auth/register` — create account.
- `POST /auth/login` — web login and httpOnly cookie.
- `POST /auth/login/token` — extension login and Bearer token.
- `POST /auth/logout` — clear web cookie.
- `GET /auth/me` — return the authenticated user.

### Documents

- `POST /documents/` — create a document and enqueue ingestion.
- `GET /documents/` — paginated user document list.
- `GET /documents/events` — authenticated SSE stream.
- `GET /documents/{id}` — document metadata and status.
- `PATCH /documents/{id}` — rename.
- `DELETE /documents/{id}` — delete document and chunks.

### Chat

- `POST /chat/` — persistent RAG chat with streamed plain text.
- `POST /chat/instant` — stateless active-page chat.
- `GET /chat/conversations/` — conversation summaries.
- `GET /chat/conversations/{id}` — messages and citations.
- `DELETE /chat/conversations/{id}` — delete conversation.

## Key request flows

### Save and ingest

1. A client posts document metadata and raw content.
2. The API commits a `processing` document and returns it.
3. FastAPI schedules ingestion as a background task.
4. Ingestion moves synchronous OpenAI/database work to a thread.
5. Content is chunked, embedded in batches, and persisted.
6. Status changes to `ready` or `failed`.
7. The backend publishes an SSE event; clients also poll readiness.

### Saved-library question

1. Authenticate and embed the question.
2. Query ready chunks belonging to the user.
3. Retrieve the four closest vectors by cosine distance.
4. Build a labeled context prompt and stream GPT-4o output.
5. Accumulate the streamed response.
6. Persist both messages and one citation per unique source document.

### Instant page question

1. The extension extracts cleaned text from the active page.
2. The API rejects content over 50,000 characters or under 50 characters.
3. The content is chunked and embedded without database writes.
4. Python cosine similarity selects four chunks.
5. GPT-4o streams an answer and all temporary page data is discarded.

## Environment variable names

### Backend / Railway

- `DATABASE_URL` — SQLAlchemy PostgreSQL connection URL.
- `AUTH_SECRET_KEY` — JWT signing secret.
- `AUTH_ALGORITHM` — normally `HS256`.
- `ACCESS_TOKEN_EXPIRE_MINUTES` — defaults to `30`.
- `OPENAI_API_KEY` — server-only OpenAI credential.
- `ENVIRONMENT` — `development` or `production`.
- `PORT` — injected by Railway; Docker defaults to `8000`.

### Frontend / Vercel

- `NEXT_PUBLIC_API_URL` — public FastAPI origin without a trailing slash.

Because the name begins with `NEXT_PUBLIC_`, it is embedded in browser code.
It may contain only a public API origin, never a secret.

### Local Docker Compose

- `POSTGRES_USER`
- `POSTGRES_PASSWORD`
- `POSTGRES_DB`
- `POSTGRES_PORT`

Keep real values in `.env`, `backend/.env`, Railway, or Vercel. Commit only
the provided `.env.example` files.

## Authentication and security notes

- Password hashes, never plaintext passwords, are persisted.
- The web JWT is httpOnly, preventing page JavaScript from reading the token
  during an XSS event. This reduces token-theft exposure; it does not by
  itself prevent XSS.
- Production cross-origin cookie auth requires HTTPS, `Secure`, and
  `SameSite=None`.
- The extension cannot rely on the web cookie, so it uses an isolated
  `chrome.storage.local` Bearer token.
- Data isolation depends on every protected query filtering by
  `current_user.id`.
- The extension's sensitive-URL check is a warning, not a comprehensive data
  loss prevention mechanism.
- CORS is currently open to HTTPS Vercel subdomains and Chrome extension
  origins. Tighten this to known production domains before wider release.

## Deployment baseline

### Local

- Compose database host port: `5433`.
- Compose service-to-service database address: `db:5432`.
- API: `127.0.0.1:8000`.
- Web app: `localhost:3000`.
- Extension: hard-coded to `127.0.0.1:8000`.

### Hosted

- FastAPI and pgvector PostgreSQL: Railway.
- Next.js: Vercel.
- The frontend currently reads `NEXT_PUBLIC_API_URL`; production calls may go
  directly to Railway, while local calls default to `/backend` and use the
  Next rewrite.
- The dedicated Next route for `/backend/documents/events` exists to preserve
  the SSE response when using the same-origin `/backend` path.

## Known limitations and technical debt

### Product

- The Settings page is not implemented.
- The extension targets localhost and is not packaged for store distribution.
- No optional extension tutorial/onboarding flow yet.
- No direct PDF, DOCX, or file upload.
- No folders/tags despite earlier UI ideas.
- No document full-content view.
- Document API pagination exists, but the Library renders only the default
  first page and has no load-more control.

### RAG quality

- There is no similarity threshold. With at least one ready document, the
  nearest chunks are returned even when weakly related.
- The “I don't know” protection guarantees a fallback only when retrieval is
  empty or the model follows its prompt; it is not a formal hallucination
  detector.
- There is no automated evaluation dataset, accuracy score, or before/after
  RAG benchmark.
- Vector search has no HNSW/IVFFlat index; exact search is acceptable for a
  small library but will not scale indefinitely.
- Content cleaning is basic DOM text extraction, not article-aware parsing.

### Reliability and scale

- FastAPI `BackgroundTasks` runs ingestion in the API process; a restart can
  lose in-flight work.
- Document SSE pub/sub is in-memory. It does not cross API processes or
  replicas.
- The 2-second Library poll is the reliability fallback but adds repeated
  list requests.
- Embedding batches that fail are skipped, which can produce partially
  ingested documents marked ready if another batch succeeds.
- No retry queue, dead-letter handling, idempotency key, or duplicate-page
  detection.
- No API rate limiting or request-size limit on saved documents.

### Engineering

- Backend unit and API tests run in CI (see README, "Tests and CI");
  frontend and extension end-to-end tests are not present yet.
- The most recent Alembic revision is a no-op and should be reviewed before
  future schema work.
- Configuration does not currently fail fast when required secrets are
  missing.
- CORS and API-origin strategy should be consolidated for production:
  either direct browser-to-Railway calls with cross-site cookies or a
  same-origin Next proxy, not an accidental mixture.
- Application logging writes both stdout and `app.log`; hosted containers
  generally need stdout only.

## Roadmap

### P0 — production correctness

- [ ] Verify registration, login, `/auth/me`, documents, streaming chat, and
  logout end-to-end on the deployed Vercel/Railway domains.
- [ ] Choose and document one production API routing strategy.
- [ ] Restrict CORS to the exact production frontend and extension origins.
- [ ] Configure the extension with the deployed API and production
  `host_permissions`.
- [ ] Add startup validation for required environment variables.
- [x] Add smoke tests for `/health`, authentication, and migrations.

### P1 — quality and reliability

- [ ] Add ingestion jobs using a durable queue and worker.
- [ ] Add retry policy and idempotent document ingestion.
- [ ] Build a small RAG evaluation set with answer support and citation
  correctness metrics.
- [ ] Add a configurable similarity threshold and retrieval diagnostics.
- [ ] Add HNSW or IVFFlat pgvector indexing after measuring dataset size and
  query performance.
- [ ] Add backend unit/integration tests and frontend end-to-end tests.
- [ ] Add CI for linting, tests, migration checks, and image builds.
- [ ] Add rate limits and payload limits.

### P2 — user experience

- [ ] Rebuild the extension popup with React/TSX and Tailwind (WXT is the
  candidate extension framework).
- [ ] Add optional first-run tutorial/demo with Skip and Replay controls.
- [ ] Add PDF/file ingestion and robust article extraction.
- [ ] Add Library pagination, search, folders, and tags.
- [ ] Add document detail/full-content view.
- [ ] Implement account and preference settings.
- [ ] Surface retry controls and clearer ingestion progress.

### P3 — observability and scale

- [ ] Add structured logs, error tracking, and latency/token/cost metrics.
- [ ] Replace in-process SSE pub/sub when running multiple replicas.
- [ ] Measure and optimize retrieval, embedding, and first-token latency.
- [ ] Add database backups and documented restore testing.

## Definition of done for future features

Before marking a roadmap item complete:

1. User-visible behavior works locally and in the intended deployed
   environment.
2. Authorization and data ownership are enforced server-side.
3. Failure, loading, and empty states are handled.
4. Database changes include reversible Alembic migrations.
5. Relevant constants and environment names are documented.
6. Tests cover the critical happy path and at least one failure path.
7. This file's completed-feature list, limitations, and roadmap are updated.

## Resume-safe accomplishments

These statements are supported by the implementation:

- Built a three-surface RAG knowledge assistant spanning a Next.js web app,
  Chrome extension, and FastAPI API.
- Batched up to 64 chunks per embeddings request, reducing request count by
  up to 64× compared with one request per chunk.
- Implemented 1,536-dimensional pgvector semantic retrieval and streamed
  GPT-4o answers grounded in four user-owned source chunks.
- Designed dual JWT delivery for web and extension clients: httpOnly cookies
  and Chrome-isolated Bearer-token storage.
- Containerized FastAPI and pgvector PostgreSQL and configured Alembic
  migrations for local and Railway deployments.
- Built a GitHub Actions CI/CD pipeline: lint, type-check and build gates
  for the web app, extension validation, and 63 backend tests (93% line
  coverage) run against a pgvector Postgres service container, with
  tagged releases publishing the extension and a versioned Docker image.

Do not claim accuracy, latency, cost, adoption, or hallucination-reduction
percentages until they have been measured with a reproducible evaluation.
