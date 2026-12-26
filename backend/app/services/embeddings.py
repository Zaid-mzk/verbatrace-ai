import math
import os
from collections.abc import Sequence
from typing import Literal, Protocol

from google import genai
from google.genai import types

EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIMENSIONS = 768
EMBEDDING_BATCH_SIZE = 100
EmbeddingTask = Literal["RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"]


class EmbeddingModels(Protocol):
    def embed_content(
        self,
        *,
        model: str,
        contents: list[str],
        config: types.EmbedContentConfig,
    ) -> types.EmbedContentResponse: ...


class EmbeddingClient(Protocol):
    models: EmbeddingModels


def normalize_embedding(values: Sequence[float]) -> list[float]:
    vector = [float(value) for value in values[:EMBEDDING_DIMENSIONS]]
    if len(vector) != EMBEDDING_DIMENSIONS or any(not math.isfinite(value) for value in vector):
        raise ValueError(f"Expected {EMBEDDING_DIMENSIONS} finite embedding values.")
    norm = math.sqrt(math.fsum(value * value for value in vector))
    if not math.isfinite(norm) or norm == 0:
        raise ValueError("Cannot normalize an embedding with a zero or non-finite norm.")
    return [value / norm for value in vector]


def create_embedding_client() -> genai.Client:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing. Set it in backend/.env.")
    return genai.Client(api_key=api_key)


def embed_texts(
    texts: Sequence[str],
    task_type: EmbeddingTask,
    client: EmbeddingClient | None = None,
) -> list[list[float]]:
    if not texts:
        return []
    embedding_client = client if client is not None else create_embedding_client()
    vectors: list[list[float]] = []
    for start in range(0, len(texts), EMBEDDING_BATCH_SIZE):
        batch = list(texts[start:start + EMBEDDING_BATCH_SIZE])
        response = embedding_client.models.embed_content(
            model=EMBEDDING_MODEL,
            contents=batch,
            config=types.EmbedContentConfig(
                task_type=task_type,
                output_dimensionality=EMBEDDING_DIMENSIONS,
            ),
        )
        if response.embeddings is None or len(response.embeddings) != len(batch):
            raise RuntimeError("Gemini returned an unexpected number of embeddings.")
        for embedding in response.embeddings:
            if embedding.values is None:
                raise RuntimeError("Gemini returned an embedding without values.")
            vectors.append(normalize_embedding(embedding.values))
    return vectors
