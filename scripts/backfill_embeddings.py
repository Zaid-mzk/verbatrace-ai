from pathlib import Path
import sys

from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.database import (
    Base,
    SessionLocal,
    engine,
    ensure_document_chunk_embedding_schema,
    ensure_document_file_data_column,
    ensure_pgvector_extension,
)
from backend.app.models import DocumentChunk
from backend.app.services.embeddings import EMBEDDING_BATCH_SIZE, create_embedding_client, embed_texts


def main() -> None:
    ensure_pgvector_extension()
    Base.metadata.create_all(bind=engine)
    ensure_document_file_data_column()
    ensure_document_chunk_embedding_schema()

    client = create_embedding_client()
    total_embedded = 0
    with SessionLocal() as db:
        while True:
            batch = db.scalars(
                select(DocumentChunk)
                .where(DocumentChunk.embedding.is_(None))
                .order_by(DocumentChunk.created_at, DocumentChunk.id)
                .limit(EMBEDDING_BATCH_SIZE)
            ).all()
            if not batch:
                break
            vectors = embed_texts(
                [chunk.content for chunk in batch],
                "RETRIEVAL_DOCUMENT",
                client,
            )
            for chunk, vector in zip(batch, vectors, strict=True):
                chunk.embedding = vector
            db.commit()
            total_embedded += len(batch)
            print(f"Embedded {total_embedded} chunks.", flush=True)
    print(f"Backfill complete. Embedded {total_embedded} chunks.")


if __name__ == "__main__":
    main()
