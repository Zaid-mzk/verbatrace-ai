import asyncio
import math
import os
import unittest
from io import BytesIO
from unittest.mock import patch
from uuid import uuid4

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "unit-test-secret-key")

from google.genai import types
from pypdf import PdfWriter
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from starlette.datastructures import Headers, UploadFile

from backend.app.services import qa_service
from backend.app.database import Base, ensure_document_chunk_embedding_schema
from backend.app.models import ChatMessage, Document, DocumentChunk, User
from backend.app.routes import document_routes
from backend.app.schemas import AskRequest
from backend.app.services.embeddings import EMBEDDING_DIMENSIONS, embed_texts, normalize_embedding
from backend.app.services.qa_service import reciprocal_rank_fusion, retrieve_chunks, retrieve_hybrid_chunks


class FakeEmbeddingModels:
    def __init__(self) -> None:
        self.calls: list[tuple[str, list[str], types.EmbedContentConfig]] = []

    def embed_content(
        self,
        *,
        model: str,
        contents: list[str],
        config: types.EmbedContentConfig,
    ) -> types.EmbedContentResponse:
        self.calls.append((model, contents, config))
        values = [3.0, 4.0] + [0.0] * (EMBEDDING_DIMENSIONS - 2)
        return types.EmbedContentResponse(
            embeddings=[types.ContentEmbedding(values=values) for _ in contents]
        )


class FakeEmbeddingClient:
    def __init__(self) -> None:
        self.models = FakeEmbeddingModels()


class EmbeddingTests(unittest.TestCase):
    def test_embedding_is_truncated_and_l2_normalized(self) -> None:
        vector = normalize_embedding([3.0, 4.0] + [0.0] * 766 + [100.0])
        self.assertEqual(len(vector), 768)
        self.assertAlmostEqual(vector[0], 0.6)
        self.assertAlmostEqual(vector[1], 0.8)
        self.assertAlmostEqual(math.sqrt(math.fsum(value * value for value in vector)), 1.0)
        with self.assertRaises(ValueError):
            normalize_embedding([0.0] * EMBEDDING_DIMENSIONS)
        with self.assertRaises(ValueError):
            normalize_embedding([1e308] * EMBEDDING_DIMENSIONS)

    def test_embedding_client_receives_model_task_and_output_dimension(self) -> None:
        client = FakeEmbeddingClient()
        texts = [f"chunk {index}" for index in range(101)]
        vectors = embed_texts(texts, "RETRIEVAL_DOCUMENT", client)
        self.assertEqual(len(vectors), 101)
        self.assertEqual([len(call[1]) for call in client.models.calls], [100, 1])
        model, contents, config = client.models.calls[0]
        self.assertEqual(model, "gemini-embedding-001")
        self.assertEqual(contents, texts[:100])
        self.assertEqual(config.task_type, "RETRIEVAL_DOCUMENT")
        self.assertEqual(config.output_dimensionality, 768)
        self.assertAlmostEqual(vectors[0][0], 0.6)


class RetrievalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite+pysqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine, expire_on_commit=False)
        self.user = User(
            name="Test User",
            email=f"{uuid4()}@example.test",
            hashed_password="not-used",
        )
        self.db.add(self.user)
        self.db.flush()
        self.document = Document(
            owner_id=self.user.id,
            original_filename="test.pdf",
            stored_filename=f"{uuid4()}.pdf",
            content_type="application/pdf",
            file_size_bytes=100,
            page_count=1,
            status="processed",
            file_data=b"%PDF",
        )
        self.db.add(self.document)
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def add_chunk(self, content: str, embedding: list[float] | None = None) -> DocumentChunk:
        chunk = DocumentChunk(
            document=self.document,
            chunk_index=len(self.document.chunks),
            page_number=1,
            content=content,
            embedding=embedding,
        )
        self.db.add(chunk)
        self.db.commit()
        return chunk

    def test_rrf_fuses_rankings_and_deduplicates_chunks(self) -> None:
        chunks = [
            DocumentChunk(id=uuid4(), document_id=self.document.id, chunk_index=i, page_number=1, content=str(i))
            for i in range(3)
        ]
        vector_results = [chunks[0], chunks[1], chunks[0]]
        lexical_results = [chunks[1], chunks[2]]
        fused = reciprocal_rank_fusion(vector_results, lexical_results, limit=3)
        self.assertEqual([chunk.id for chunk in fused], [chunks[1].id, chunks[0].id, chunks[2].id])

    def test_sqlite_startup_migration_adds_embedding_column(self) -> None:
        with self.engine.begin() as connection:
            connection.exec_driver_sql("ALTER TABLE document_chunks DROP COLUMN embedding")
        ensure_document_chunk_embedding_schema(self.engine)
        columns = {
            column["name"]
            for column in inspect(self.engine).get_columns("document_chunks")
        }
        self.assertIn("embedding", columns)

    def test_missing_embeddings_preserves_lexical_results_without_query_embedding(self) -> None:
        first = self.add_chunk("Python is used for data analysis and scripts.")
        self.add_chunk("The report describes a project timeline.")
        chunks = list(self.document.chunks)
        question = "Which programming language is used?"
        expected = retrieve_chunks(question, chunks)
        with patch.object(qa_service, "embed_texts") as embed:
            actual = retrieve_hybrid_chunks(
                question, chunks, self.db, self.document.id, self.user.id
            )
        embed.assert_not_called()
        self.assertEqual([chunk.id for chunk in actual], [chunk.id for chunk in expected])
        self.assertIn(first.id, [chunk.id for chunk in actual])

    def test_query_embedding_failure_falls_back_to_lexical_results(self) -> None:
        vector = normalize_embedding([1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1))
        self.add_chunk("Python is used for data analysis and scripts.", vector)
        chunks = list(self.document.chunks)
        question = "Which programming language is used?"
        expected = retrieve_chunks(question, chunks)
        with patch.object(qa_service, "embed_texts", side_effect=RuntimeError("quota")):
            with self.assertLogs("backend.app.services.qa_service", level="WARNING"):
                actual = retrieve_hybrid_chunks(
                    question, chunks, self.db, self.document.id, self.user.id
                )
        self.assertEqual([chunk.id for chunk in actual], [chunk.id for chunk in expected])

    def test_sqlite_upload_and_ask_use_stored_embeddings(self) -> None:
        pdf_stream = BytesIO()
        writer = PdfWriter()
        writer.add_blank_page(width=100, height=100)
        writer.write(pdf_stream)
        pdf_bytes = pdf_stream.getvalue()
        vector = normalize_embedding([1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1))

        with patch.object(
            document_routes, "extract_pages", return_value=["The pilot program starts in March."]
        ), patch.object(document_routes, "embed_texts", return_value=[vector]) as embed_docs:
            uploaded = asyncio.run(document_routes.upload_document(
                UploadFile(
                    file=BytesIO(pdf_bytes),
                    filename="smoke.pdf",
                    headers=Headers({"content-type": "application/pdf"}),
                ),
                self.user,
                self.db,
            ))
        embed_docs.assert_called_once()
        document = self.db.get(Document, uploaded.id)
        self.assertIsNotNone(document)
        self.assertEqual(document.chunks[0].embedding, vector)

        with patch.object(qa_service, "embed_texts", return_value=[vector]), patch.object(
            document_routes, "answer_question", return_value="The pilot starts in March. [Page 1]"
        ):
            answer = document_routes.ask_document(
                uploaded.id,
                AskRequest(question="When does the pilot program start?"),
                self.user,
                self.db,
            )
        self.assertEqual(answer.answer, "The pilot starts in March. [Page 1]")
        self.assertEqual(
            len(self.db.scalars(
                select(ChatMessage).where(ChatMessage.document_id == uploaded.id)
            ).all()),
            2,
        )

    def test_upload_succeeds_with_null_embeddings_when_embedding_api_fails(self) -> None:
        pdf_stream = BytesIO()
        writer = PdfWriter()
        writer.add_blank_page(width=100, height=100)
        writer.write(pdf_stream)
        with patch.object(
            document_routes, "extract_pages", return_value=["A chunk with useful text."]
        ), patch.object(
            document_routes, "embed_texts", side_effect=RuntimeError("quota")
        ), self.assertLogs("backend.app.routes.document_routes", level="WARNING"):
            uploaded = asyncio.run(document_routes.upload_document(
                UploadFile(
                    file=BytesIO(pdf_stream.getvalue()),
                    filename="no-embedding.pdf",
                    headers=Headers({"content-type": "application/pdf"}),
                ),
                self.user,
                self.db,
            ))
        document = self.db.get(Document, uploaded.id)
        self.assertIsNotNone(document)
        self.assertIsNone(document.chunks[0].embedding)


if __name__ == "__main__":
    unittest.main()
