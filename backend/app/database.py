import os
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import LargeBinary, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import NullPool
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


class Base(DeclarativeBase):
    pass
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
