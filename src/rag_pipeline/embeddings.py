# embeddings.py: provides OpenAI embeddings and deterministic normalization helpers

from collections.abc import Sequence
import numpy as np
from langchain_openai import ChatOpenAI

from rag_pipeline.config import Settings


# Define the small interface used by semantic chunking, indexing, and query retrieval.
class EmbeddingProvider:
    # Embed a batch of text strings as a two-dimensional float32 matrix.
    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        raise NotImplementedError

    # Embed one query as a one-dimensional float32 vector.
    def embed_query(self, text: str) -> np.ndarray:
        raise NotImplementedError


# Create a chat client using the requesting user's key or the local default.
# Honors OPENAI_BASE_URL for OpenAI-compatible endpoints (e.g. OpenCode Go).
def _chat_headers(settings: Settings) -> dict[str, str] | None:
    # OpenCode Go chat endpoints require x-opencode-session for routing.
    if settings.openai_base_url and "opencode.ai" in settings.openai_base_url:
        return {"x-opencode-session": settings.opencode_session_id}
    return None


def build_chat_client(
    provider: str,
    model: str,
    api_key: str,
    base_url: str | None,
    session_header: str | None = None,
):
    """Build a chat client for any supported provider."""
    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(model=model, api_key=api_key, temperature=0)
    headers = {"x-opencode-session": session_header} if session_header else None
    return ChatOpenAI(
        model=model,
        temperature=0,
        api_key=api_key,
        base_url=base_url,
        default_headers=headers,
    )


def llm(
    settings: Settings,
    api_key: str | None = None,
    provider: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
) -> ChatOpenAI:
    key = api_key or settings.openai_api_key
    if not key:
        raise RuntimeError("An OpenAI API key is required for model calls.")
    resolved_provider = provider or "openai"
    if provider is None and settings.openai_base_url:
        if "opencode.ai" in settings.openai_base_url:
            resolved_provider = "opencode"
        elif "generativelanguage.googleapis.com" in settings.openai_base_url:
            resolved_provider = "gemini"
    if resolved_provider == "anthropic":
        return build_chat_client(resolved_provider, model or settings.chat_model, key, None)
    resolved_base = base_url if base_url is not None else settings.openai_base_url
    session_header = None
    if resolved_base and "opencode.ai" in resolved_base:
        session_header = settings.opencode_session_id
    return ChatOpenAI(
        model=model or settings.chat_model,
        temperature=0,
        api_key=key,
        base_url=resolved_base,
        default_headers=(
            {"x-opencode-session": session_header} if session_header else None
        ),
    )


# Wrap OpenAI's text-embedding-3-small-compatible endpoint behind the local interface.
class OpenAIEmbeddingProvider(EmbeddingProvider):
    # Initialize the OpenAI embeddings client without embedding or downloading anything.
    def __init__(
        self,
        settings: Settings,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
    ):
        key = api_key or settings.openai_api_key
        if not key:
            raise RuntimeError("An OpenAI API key is required for embeddings.")
        from langchain_openai import OpenAIEmbeddings

        self.client = OpenAIEmbeddings(
            model=model or settings.embedding_model,
            api_key=key,
            base_url=base_url if base_url is not None else settings.openai_base_url,
        )

    # Embed documents in bounded batches to avoid oversized API requests.
    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, 0), dtype=np.float32)
        vectors: list[list[float]] = []
        for offset in range(0, len(texts), 128):
            vectors.extend(self.client.embed_documents(list(texts[offset : offset + 128])))
        return np.asarray(vectors, dtype=np.float32)

    # Embed one question and return the normalized numeric representation.
    def embed_query(self, text: str) -> np.ndarray:
        return np.asarray(self.client.embed_query(text), dtype=np.float32)
