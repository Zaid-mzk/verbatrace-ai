from contextlib import asynccontextmanager
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import models
from .database import (
    Base,
    engine,
    ensure_document_chunk_embedding_schema,
    ensure_document_file_data_column,
    ensure_pgvector_extension,
)
from .routes.auth_routes import router as auth_router
from .routes.document_routes import router as document_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_pgvector_extension()
    Base.metadata.create_all(bind=engine)
    ensure_document_file_data_column()
    ensure_document_chunk_embedding_schema()
    yield


app = FastAPI(title="VerbaTrace AI API", version="0.1.0", lifespan=lifespan)

allowed_origins = ["http://localhost:5173"]
frontend_origin = os.getenv("FRONTEND_ORIGIN", "").strip()
if frontend_origin and frontend_origin not in allowed_origins:
    allowed_origins.append(frontend_origin)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(document_router)


@app.get("/health")
def health_check():
    return {"status": "ok"}
