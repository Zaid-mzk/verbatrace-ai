# VerbaTrace AI

VerbaTrace AI is a document intelligence platform. Current build includes account registration and login, JWT authentication, a protected dashboard, and local PostgreSQL development, with PDF upload, document chat, and retrieval-augmented generation in active development.

## Requirements

- Node.js 20.19+ or 22.12+
- Python 3.10+
- Docker Desktop with Docker Compose

## Run locally on Windows

Open three PowerShell terminals in the project folder.

### 1. Start PostgreSQL

```powershell
docker compose up -d postgres
```

### 2. Configure and start the backend

```powershell
Copy-Item backend\.env.example backend\.env
py -m venv backend\.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --app-dir backend
```

The backend runs at `http://localhost:8000`; interactive API documentation is at `http://localhost:8000/docs`.

For Neon, set `DATABASE_URL` in `backend\.env` to the Neon connection string; `postgres://` and `postgresql://` URLs are automatically configured to use the installed psycopg 3 driver. Before deploying, replace `SECRET_KEY` with a long, random value. Keep `.env` files private.

### 3. Install and start the frontend

```powershell
Copy-Item frontend\.env.example frontend\.env
Set-Location frontend
npm install
npm run dev
```

Open `http://localhost:5173`. If the frontend uses a different API origin, set `VITE_API_URL` in `frontend\.env` and restart Vite.

To stop the local database:

```powershell
docker compose down
```

## Backend API

- `POST /api/auth/register` — create an account and return a bearer token
- `POST /api/auth/login` — authenticate and return a bearer token
- `GET /api/auth/me` — return the authenticated account
- `GET /health` — basic API health check

The backend reads `DATABASE_URL` and `SECRET_KEY` from `backend/.env`. SQLAlchemy creates the Phase 1 tables when the API starts.

## Files created

### Frontend

- `frontend/src/pages/Login.tsx` — sign-in form, validation, server errors, and free-server wake-up note.
- `frontend/src/pages/Register.tsx` — account creation form with password confirmation and validation.
- `frontend/src/pages/Dashboard.tsx` — protected page displaying the signed-in user’s name and email.
- `frontend/src/components/Navbar.tsx` — dark workspace sidebar with account details and logout.
- `frontend/src/components/ProtectedRoute.tsx` — blocks dashboard access until authenticated.
- `frontend/src/services/api.ts` — Axios client using `VITE_API_URL` and adding the saved JWT to requests.
- `frontend/src/context/AuthContext.tsx` — loads the current user, saves authentication state in localStorage, and provides login/register/logout.
- `frontend/src/App.tsx`, `frontend/src/main.tsx`, `frontend/src/index.css` — routes, app startup, and Tailwind/global styles.
- `frontend/package.json`, `frontend/vite.config.ts`, `frontend/tsconfig.json`, `frontend/tailwind.config.js`, `frontend/postcss.config.js`, `frontend/index.html` — frontend build and tool configuration.
- `frontend/.env.example` — frontend API URL example.

### Backend and root

- `backend/app/main.py` — FastAPI application, CORS, startup table creation, and health endpoint.
- `backend/app/database.py` — loads environment settings and configures SQLAlchemy sessions.
- `backend/app/models.py` — UUID-based user database model.
- `backend/app/schemas.py` — request and response validation schemas.
- `backend/app/auth.py` — bcrypt password helpers and seven-day JWT creation/decoding.
- `backend/app/routes/auth_routes.py` — registration, login, and authenticated current-user routes.
- `backend/requirements.txt` — backend dependencies.
- `backend/.env.example` — local PostgreSQL URL and secret-key placeholders.
- `docker-compose.yml` — local PostgreSQL service only.
- `.gitignore` — excludes secrets, virtual environments, and generated dependencies/build output.
- `README.md` — setup instructions and API summary.
