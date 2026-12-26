# VerbaTrace AI

Chat with PDFs and get grounded answers with inline page citations.

## Live demo

`https://<your-vercel-project>.vercel.app` (replace with the deployed URL)

## Screenshot

![Dashboard](docs/screenshot.png)

## Features

- User registration and login with bearer-token authentication.
- PDF upload, page-by-page text extraction, and overlapping text chunking.
- Conversational Q&A with per-document chat history persisted in the database.
- Inline page-citation chips beside cited answer text, linked to the PDF preview.
- Source excerpts selected for relevance to the answer and question.
- In-browser PDF preview with custom page controls synchronized to citations.
- Direct metadata answers for page count, filename, file size, and chunk count.
- Document deletion, including associated chunks, messages, and stored PDF.
- Responsive Chat/PDF tabs on smaller screens.

## Tech stack

| Area | Technologies |
| --- | --- |
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, React Router, Axios, react-markdown |
| API | Python, FastAPI, Pydantic |
| Database and vector search | PostgreSQL, SQLAlchemy 2, Psycopg 3, pgvector; SQLite stores vectors as JSON for local use |
| PDF processing | pypdf |
| Answer generation | Google Gemini via `google-genai` |
| Authentication | JWT via `python-jose`; password hashing via Passlib and bcrypt |
| File storage | PDF bytes in the `documents.file_data` database column; legacy disk files remain readable |

## How it works

1. The API validates an uploaded PDF (under 4 MiB), stores its bytes in the database, and extracts text page by page with `pypdf`.
2. Extracted page text is split into chunks of about 1,000 characters with 150 characters of overlap. Empty pages are skipped.
3. On upload, chunks are batch-embedded with Gemini `gemini-embedding-001` using the `RETRIEVAL_DOCUMENT` task type. Vectors are reduced to 768 dimensions and L2-normalized before storage. PostgreSQL stores `pgvector` vectors; SQLite uses JSON vectors for local development.
4. For a question, the API batch-embeds the query with `RETRIEVAL_QUERY`. It combines the top 20 cosine-distance vector matches and top 20 lexical matches (keyword-frequency scoring with synonym expansion) using Reciprocal Rank Fusion: `score(d) = sum(1 / (60 + rank))` over the result lists containing document chunk `d`. The highest-ranked five chunks are passed to answer generation. Summary-style queries use the existing distributed lexical sampling to form their lexical candidates.
5. If a document has no stored embeddings or query embedding fails, retrieval falls back to the existing lexical-only behavior. Uploads also continue if chunk embedding fails; the warning is logged and those chunks keep null embeddings.
6. The selected excerpts and question are sent to Gemini with instructions to answer from the document and cite factual claims with page numbers. The API filters source chunks by cited pages and selects concise, sentence-level excerpts relevant to the question and answer. The resulting question, answer, and sources are stored as chat messages.

Questions about supported document metadata are answered directly from stored document fields rather than sent to the language model.

## Project structure

```text
.
├── backend/
│   ├── app/
│   │   ├── routes/          # Authentication and document API
│   │   ├── services/        # PDF extraction, chunking, embeddings, retrieval, and Q&A
│   │   ├── models.py        # Users, documents, chunks, and chat messages
│   │   ├── schemas.py       # API request and response models
│   │   ├── database.py      # SQLAlchemy engine and sessions
│   │   └── main.py          # FastAPI application and startup
│   ├── requirements.txt
│   └── .env.example
├── api/
│   └── index.py            # Vercel FastAPI function entrypoint
├── scripts/
│   └── backfill_embeddings.py
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── context/
│   │   ├── pages/           # Login, registration, and dashboard
│   │   └── services/        # API client
│   ├── package.json
│   └── .env.example
├── requirements.txt        # Python function dependencies for Vercel
├── .python-version         # Vercel Python runtime
├── vercel.json             # Frontend build and API/SPA routing
└── docker-compose.yml      # Local PostgreSQL service
```

## Local setup

Requirements: Python 3.10+, Node.js, npm, and Docker Compose.

### 1. Start PostgreSQL

From the repository root:

```powershell
docker compose up -d postgres
```

### 2. Configure and start the backend

```powershell
Copy-Item backend\.env.example backend\.env
```

Edit `backend\.env` with your database URL and a long random `SECRET_KEY`. Add `GEMINI_API_KEY` for language-model answers. The `.env.example` database URL is only a local development example; use credentials appropriate to your environment. `FRONTEND_ORIGIN` defaults to the local Vite origin shown there.

```powershell
py -m venv backend\.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --app-dir backend
```

The API runs at `http://localhost:8000`; interactive API documentation is available at `http://localhost:8000/docs`.

To create embeddings for chunks already in the database, run:

```powershell
.\backend\.venv\Scripts\python.exe scripts\backfill_embeddings.py
```

### 3. Configure and start the frontend

In a separate terminal:

```powershell
Copy-Item frontend\.env.example frontend\.env
Set-Location frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Set `VITE_API_URL` in `frontend\.env` if the backend uses a different base URL.

The backend calls SQLAlchemy `Base.metadata.create_all()` during application startup. Startup also idempotently adds `documents.file_data` and `document_chunks.embedding` to existing SQLite/PostgreSQL databases; PostgreSQL enables `pgvector` and ensures the HNSW cosine index. There is no general migration tool configured, so other existing schema changes require a migration.

### Environment variables

Use placeholder values in local environment files and keep real secrets out of source control.

| Variable | Used by | Purpose | Placeholder value |
| --- | --- | --- | --- |
| `DATABASE_URL` | Backend | SQLAlchemy database connection | `postgresql+psycopg://<user>:<password>@<host>:<port>/<database>` |
| `SECRET_KEY` | Backend | Signs authentication tokens | `<long-random-secret>` |
| `GEMINI_API_KEY` | Backend | Authenticates Gemini requests | `<your-gemini-api-key>` |
| `GEMINI_MODEL` | Backend, optional | Selects the Gemini model; defaults to `gemini-3.5-flash-lite` | `<model-name>` |
| `FRONTEND_ORIGIN` | Backend, optional | Additional allowed browser origin; localhost remains allowed | `<frontend-origin>` |
| `VITE_API_URL` | Frontend, optional | API base URL; defaults to localhost in development and same-origin in production | `<backend-base-url>` |

## Deploy to Vercel and Neon

1. Create a Neon PostgreSQL database and copy its pooled connection string. Set it as Vercel's `DATABASE_URL`; PostgreSQL connections use `NullPool` for serverless execution.
2. Import this repository into Vercel with the repository root as the project root. The root `vercel.json` builds the frontend into `frontend/dist`, routes `/api/*` and `/health` to the FastAPI function, and sends remaining app routes to the SPA entry point. Existing static output files are served before rewrites are applied.
3. Configure these Vercel environment variables for Production (and Preview if required):
   - `DATABASE_URL` — Neon pooled PostgreSQL URL.
   - `SECRET_KEY` — long, random signing secret.
   - `GEMINI_API_KEY` — API key for Gemini-powered answers.
   - `FRONTEND_ORIGIN` — deployed frontend origin, such as `https://<your-vercel-project>.vercel.app`.
   - `GEMINI_MODEL` — optional; defaults to `gemini-3.5-flash-lite`.
4. Leave `VITE_API_URL` unset for the combined Vercel deployment; production then uses same-origin API requests. Set it only when the frontend and backend are hosted separately.

Uploads are limited to 4 MiB. The database stores uploaded PDF bytes, so keep this limit in mind when sizing the Neon database and planning usage.

## API endpoints

Protected endpoints require an `Authorization: Bearer <token>` header.

| Method | Path | Authentication |
| --- | --- | --- |
| `GET` | `/health` | Public |
| `POST` | `/api/auth/register` | Public |
| `POST` | `/api/auth/login` | Public |
| `GET` | `/api/auth/me` | Bearer token |
| `POST` | `/api/documents/upload` | Bearer token |
| `GET` | `/api/documents` | Bearer token |
| `DELETE` | `/api/documents/{document_id}` | Bearer token |
| `GET` | `/api/documents/{document_id}/file` | Bearer token |
| `POST` | `/api/documents/{document_id}/ask` | Bearer token |
| `GET` | `/api/documents/{document_id}/messages` | Bearer token |

## Future improvements

- Highlight cited passages directly in the PDF.
- Evaluate and tune hybrid retrieval and reranking.
- Add OCR support for scanned PDFs.
- Stream generated answers to the chat interface.
