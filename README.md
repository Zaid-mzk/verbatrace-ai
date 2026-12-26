# VerbaTrace AI

Chat with PDFs and get grounded answers with inline page citations.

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
| Database | PostgreSQL, SQLAlchemy 2, Psycopg 3 |
| PDF processing | pypdf |
| Answer generation | Google Gemini via `google-genai` |
| Authentication | JWT via `python-jose`; password hashing via Passlib and bcrypt |
| File storage | PDF bytes in the `documents.file_data` database column; legacy disk files remain readable |

## How it works

1. The API validates an uploaded PDF (under 4 MiB), stores its bytes in the database, and extracts text page by page with `pypdf`.
2. Extracted page text is split into chunks of about 1,000 characters with 150 characters of overlap. Empty pages are skipped.
3. For a question, retrieval scores chunks by keyword frequency, with a small built-in synonym expansion. Summary-style requests sample chunks across the document. This is lexical retrieval; the project does not currently use embeddings or a vector database.
4. The selected excerpts and question are sent to Gemini with instructions to answer from the document and cite factual claims with page numbers.
5. The API filters source chunks by cited pages and selects concise, sentence-level excerpts relevant to the question and answer. The resulting question, answer, and sources are stored as chat messages.

Questions about supported document metadata are answered directly from stored document fields rather than sent to the language model.

## Project structure

```text
.
├── backend/
│   ├── app/
│   │   ├── routes/          # Authentication and document API
│   │   ├── services/        # PDF extraction, chunking, retrieval, and Q&A
│   │   ├── models.py        # Users, documents, chunks, and chat messages
│   │   ├── schemas.py       # API request and response models
│   │   ├── database.py      # SQLAlchemy engine and sessions
│   │   └── main.py          # FastAPI application and startup
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── context/
│   │   ├── pages/           # Login, registration, and dashboard
│   │   └── services/        # API client
│   ├── package.json
│   └── .env.example
└── docker-compose.yml       # Local PostgreSQL service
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

Edit `backend\.env` with your database URL and a long random `SECRET_KEY`. Add `GEMINI_API_KEY` for language-model answers. The `.env.example` database URL is only a local development example; use credentials appropriate to your environment.

```powershell
py -m venv backend\.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --app-dir backend
```

The API runs at `http://localhost:8000`; interactive API documentation is available at `http://localhost:8000/docs`.

### 3. Configure and start the frontend

In a separate terminal:

```powershell
Copy-Item frontend\.env.example frontend\.env
Set-Location frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Set `VITE_API_URL` in `frontend\.env` if the backend uses a different base URL.

The backend imports its models and calls SQLAlchemy `Base.metadata.create_all()` during application startup. A targeted, idempotent startup check adds the nullable `documents.file_data` column to existing SQLite and PostgreSQL databases. There is no general migration tool configured; other existing schema changes require a migration.

### Environment variables

Use placeholder values in local environment files and keep real secrets out of source control.

| Variable | Used by | Purpose | Placeholder value |
| --- | --- | --- | --- |
| `DATABASE_URL` | Backend | SQLAlchemy database connection | `postgresql+psycopg://<user>:<password>@<host>:<port>/<database>` |
| `SECRET_KEY` | Backend | Signs authentication tokens | `<long-random-secret>` |
| `GEMINI_API_KEY` | Backend | Authenticates Gemini requests | `<your-gemini-api-key>` |
| `GEMINI_MODEL` | Backend, optional | Selects the Gemini model; defaults to `gemini-3.5-flash-lite` | `<model-name>` |
| `VITE_API_URL` | Frontend, optional | API base URL; defaults to `http://localhost:8000` | `<backend-base-url>` |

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
- Add embedding-based retrieval and vector search.
- Add OCR support for scanned PDFs.
- Stream generated answers to the chat interface.
