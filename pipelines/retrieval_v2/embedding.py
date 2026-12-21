"""Embedding model and reranker loading for retrieval v2 (D41 steps 7 and 8). Models are pinned to a revision."""
from __future__ import annotations

from dataclasses import dataclass

MINILM = "all-MiniLM-L6-v2"  # v1's model (no pinned revision: v1 never pinned one)
BGE_SMALL = "BAAI/bge-small-en-v1.5"
BGE_SMALL_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"  # checked on Hugging Face 21 Dec 2026, MIT
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "  # model card: queries only
BGE_RERANKER = "BAAI/bge-reranker-base"
BGE_RERANKER_REVISION = "2cfc18c9415c912f9d8155881c133215df768a70"  # checked on Hugging Face 21 Dec 2026, MIT
BGE_RERANKER_MAX_LENGTH = 512


@dataclass
class SBEmbedder:
    """sentence-transformers model with an optional query prefix. Passages never get the prefix."""
    name: str = MINILM
    revision: str | None = None
    query_prefix: str = ""
    normalize: bool = False  # v1's MiniLM vectors are not normalised (cosine in Qdrant makes that irrelevant)

    def __post_init__(self):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(self.name, revision=self.revision)
        self.dim = self.model.get_sentence_embedding_dimension()

    @property
    def max_seq_length(self) -> int:
        return self.model.max_seq_length

    def count_tokens(self, text: str) -> int:
        return len(self.model.tokenizer(text, add_special_tokens=True)["input_ids"])

    def embed_query(self, text: str) -> list[float]:
        return self.model.encode(self.query_prefix + text, normalize_embeddings=self.normalize).tolist()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self.model.encode(texts, normalize_embeddings=self.normalize, show_progress_bar=False).tolist()


@dataclass
class CrossEncoderV2:
    """Cross-encoder with a `.model.predict(pairs)` like v1's CrossEncoderReranker."""
    name: str
    revision: str | None = None
    max_length: int | None = None

    def __post_init__(self):
        from sentence_transformers import CrossEncoder
        kwargs = {"revision": self.revision} if self.revision else {}
        if self.max_length:
            kwargs["max_length"] = self.max_length
        self.model = CrossEncoder(self.name, **kwargs)


def minilm_embedder() -> SBEmbedder:
    return SBEmbedder()


def bge_small_embedder() -> SBEmbedder:
    return SBEmbedder(BGE_SMALL, BGE_SMALL_REVISION, BGE_QUERY_PREFIX, normalize=True)


def bge_reranker() -> CrossEncoderV2:
    return CrossEncoderV2(BGE_RERANKER, BGE_RERANKER_REVISION, BGE_RERANKER_MAX_LENGTH)
