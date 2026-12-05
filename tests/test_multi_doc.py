"""Multi-document retrieval: questions must surface chunks from the relevant doc."""

import numpy as np

from rag_pipeline.chunking import ChunkStrategy
from rag_pipeline.config import Settings
from rag_pipeline.embeddings import EmbeddingProvider
from rag_pipeline.models import AccessContext
from rag_pipeline.retrieval import HybridRetriever
from rag_pipeline.storage import KnowledgeBase


class KeywordEmbeddings(EmbeddingProvider):
    """Deterministic axis-aligned vectors: one axis per keyword."""

    AXES = ("python", "design", "finance")

    def _vector(self, text: str) -> np.ndarray:
        lowered = text.casefold()
        return np.array(
            [1.0 if keyword in lowered else 0.0 for keyword in self.AXES],
            dtype=np.float32,
        )

    def embed_documents(self, texts) -> np.ndarray:
        return np.asarray([self._vector(text) for text in texts], dtype=np.float32)

    def embed_query(self, text: str) -> np.ndarray:
        return np.asarray(self._vector(text), dtype=np.float32)


def _settings(tmp_path) -> Settings:
    base = Settings.from_env()
    return base.__class__(
        **{**base.__dict__, "data_dir": tmp_path, "reranker_enabled": False}
    )


def _scope() -> AccessContext:
    return AccessContext(
        user_id="u1",
        workspace_id="ws1",
        roles=frozenset({"admin"}),
        permissions=frozenset({"documents:read", "documents:query"}),
        platform_admin=False,
    )


def test_hybrid_retrieval_prefers_relevant_document(tmp_path):
    settings = _settings(tmp_path)
    knowledge = KnowledgeBase(settings, KeywordEmbeddings())
    scope = _scope()
    knowledge.ingest(
        "akshay_resume.txt",
        b"Akshay is a python developer. Python asyncio and FastAPI expert.",
        "recursive",
        scope,
        ["employee"],
        KeywordEmbeddings(),
    )
    knowledge.ingest(
        "priya_resume.txt",
        b"Priya is a product designer. Figma design systems and UX research.",
        "recursive",
        scope,
        ["employee"],
        KeywordEmbeddings(),
    )
    assert len(knowledge.list_documents(scope)) == 2

    retriever = HybridRetriever(knowledge, KeywordEmbeddings(), settings, None)
    chunks, confidence = retriever.search("python developer", "hybrid", scope)
    assert chunks, "expected retrieved chunks"
    assert chunks[0].chunk.source == "akshay_resume.txt"
    assert confidence > 0


def test_sparse_retrieval_finds_literal_terms(tmp_path):
    settings = _settings(tmp_path)
    knowledge_base = KnowledgeBase(settings, KeywordEmbeddings())
    scope = _scope()
    knowledge_base.ingest(
        "akshay_resume.txt",
        b"Akshay is a python developer.",
        "recursive",
        scope,
        ["employee"],
        KeywordEmbeddings(),
    )
    knowledge_base.ingest(
        "priya_resume.txt",
        b"Priya is a product designer.",
        "recursive",
        scope,
        ["employee"],
        KeywordEmbeddings(),
    )
    retriever = HybridRetriever(knowledge_base, KeywordEmbeddings(), settings, None)
    chunks, _ = retriever.search("designer", "sparse", scope)
    assert chunks
    assert all(chunk.chunk.source == "priya_resume.txt" for chunk in chunks)


def test_exhaustive_questions_get_wider_evidence_window(tmp_path):
    settings = _settings(tmp_path)
    knowledge_base = KnowledgeBase(settings, KeywordEmbeddings())
    scope = _scope()
    for index in range(8):
        knowledge_base.ingest(
            f"chapter_{index}.txt",
            f"Chapter {index} introduces hero number {index} of the saga.".encode(),
            "recursive",
            scope,
            ["employee"],
            KeywordEmbeddings(),
        )
    retriever = HybridRetriever(knowledge_base, KeywordEmbeddings(), settings, None)
    normal, _ = retriever.search("hero saga", "hybrid", scope)
    wide, _ = retriever.search("list all heroes of the saga", "hybrid", scope)
    assert len(wide) > len(normal)
    assert len(wide) == 8
