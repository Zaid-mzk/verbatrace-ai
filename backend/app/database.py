import os
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import JSON, LargeBinary, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import NullPool
from pgvector.sqlalchemy import Vector
load_dotenv(Path(__file__).resolve().parent.parent / ".env")
database_url = os.getenv("DATABASE_URL")
if not database_url:
    raise RuntimeError("DATABASE_URL is missing. Set it in backend/.env.")
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql+psycopg://", 1)
elif database_url.startswith("postgresql://"):
    database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)
if database_url.startswith("postgresql"):
    engine = create_engine(database_url, poolclass=NullPool, pool_pre_ping=True)
else:
    engine = create_engine(database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def ensure_document_file_data_column() -> None:
    file_data_type = LargeBinary().compile(dialect=engine.dialect)
    with engine.begin() as connection:
        if engine.dialect.name == "postgresql":
            connection.execute(text(
                f"ALTER TABLE documents ADD COLUMN IF NOT EXISTS file_data {file_data_type}"
            ))
            return
        columns = {column["name"] for column in inspect(connection).get_columns("documents")}
        if "file_data" not in columns:
            connection.execute(text(
                f"ALTER TABLE documents ADD COLUMN file_data {file_data_type}"
            ))


def ensure_pgvector_extension(bind=engine) -> None:
    if bind.dialect.name == "postgresql":
        with bind.begin() as connection:
            connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))


def ensure_document_chunk_embedding_schema(bind=engine) -> None:
    embedding_type = Vector(768).with_variant(JSON(none_as_null=True), "sqlite").compile(dialect=bind.dialect)
    with bind.begin() as connection:
        if bind.dialect.name == "postgresql":
            connection.execute(text(
                f"ALTER TABLE document_chunks ADD COLUMN IF NOT EXISTS embedding {embedding_type}"
            ))
            connection.execute(text(
                "CREATE INDEX IF NOT EXISTS document_chunks_embedding_hnsw_idx "
                "ON document_chunks USING hnsw (embedding vector_cosine_ops)"
            ))
            return
        columns = {column["name"] for column in inspect(connection).get_columns("document_chunks")}
        if "embedding" not in columns:
            connection.execute(text(
                f"ALTER TABLE document_chunks ADD COLUMN embedding {embedding_type}"
            ))


class Base(DeclarativeBase):
    pass
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
