"""Embedding providers for pgvector storage and semantic search.

Groq handles LLM chat/answer generation, not text embeddings. By default this
uses local `sentence-transformers` (all-MiniLM-L6-v2, 384 dimensions) so
embeddings are free and never leave your infrastructure.
"""

from __future__ import annotations

import math
from typing import Protocol

from app.config import Settings


class EmbeddingProviderError(RuntimeError):
    """Raised when the configured embedding provider is unavailable."""


class Embedder(Protocol):
    dimension: int

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        ...

    def embed_query(self, text: str) -> list[float]:
        ...


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two equal-length vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class SentenceTransformerEmbedder:
    """Local sentence-transformers embedder (free, runs on CPU/GPU)."""

    def __init__(self, model_name: str, dimension: int) -> None:
        self.model_name = model_name
        self.dimension = dimension
        self._model = None

    def _load(self):
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as exc:
                raise EmbeddingProviderError(
                    "sentence-transformers is not installed. Run: "
                    "pip install -r backend/requirements-embeddings.txt"
                ) from exc
            self._model = SentenceTransformer(self.model_name)
        return self._model

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._load()
        vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return [vec.tolist() for vec in vectors]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_texts([text])[0]


def build_embedder(settings: Settings) -> Embedder:
    if settings.embedding_provider == "sentence_transformers":
        return SentenceTransformerEmbedder(
            model_name=settings.embedding_model,
            dimension=settings.embedding_dim,
        )
    raise EmbeddingProviderError(
        f"Unsupported EMBEDDING_PROVIDER '{settings.embedding_provider}'. "
        "Use 'sentence_transformers'."
    )
