# service.py: wires embeddings, persistent storage, retrieval, generation, and LangGraph

import hashlib
import re
import threading
from collections import OrderedDict
from uuid import UUID

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from sqlalchemy.engine import make_url

from rag_pipeline.config import Settings
from rag_pipeline.conversations import conversation_thread_id
from rag_pipeline.embeddings import EmbeddingProvider, OpenAIEmbeddingProvider
from rag_pipeline.generation import AnswerGenerator
from rag_pipeline.graph import build_graph
from rag_pipeline.lexical_store import LexicalStore
from rag_pipeline.models import AccessContext, AnswerResponse, AnswerState
from rag_pipeline.providers import ProviderSelection, ProviderStore, default_selection
from rag_pipeline.retrieval import CrossEncoderReranker, HybridRetriever
from rag_pipeline.storage import KnowledgeBase
from rag_pipeline.vector_store import VectorStore


# Conversational openers carry no retrievable content — answer them directly
# instead of running the retrieval gate (which would abstain at 0% confidence).
_GREETING_PATTERN = re.compile(
    r"^(hi+|hii+|hello+|hey+|yo|namaste|namaskar|good\s+(morning|afternoon|evening|day)"
    r"|how\s+are\s+you|howdy|greetings)(\s+(there|bot|assistant|buddy|friend))?\s*[!.,?]*$"
)
_THANKS_PATTERN = re.compile(
    r"^(thanks?|thank\s+you(\s+very\s+much)?|thx|dhanyavad\w*)(\s+(so\s+much|a\s+lot))?\s*[!.,?]*$"
)
_FAREWELL_PATTERN = re.compile(
    r"^(bye+|goodbye|good\s*bye|see\s+you(\s+later)?|take\s+care)\s*[!.,?]*$"
)
_ACK_PATTERN = re.compile(
    r"^(ok|okay|k|cool|nice|great|awesome|perfect|got\s+it|understood|makes\s+sense)\s*[!.,?]*$"
)
_HELP_PATTERN = re.compile(
    r"^(help|what\s+can\s+you\s+do|who\s+are\s+you|how\s+does\s+this\s+work)\s*[?.!]*$"
)


def small_talk_reply(question: str) -> str | None:
    """Return a direct reply for greetings/thanks/farewells, else None."""
    normalized = question.strip().casefold()
    if _GREETING_PATTERN.fullmatch(normalized):
        return (
            "Hello! I'm your document assistant — ask me anything about the "
            "documents in this workspace and I'll answer with cited evidence. "
            "Try “Summarize this document” or “What are the key points?”."
        )
    if _THANKS_PATTERN.fullmatch(normalized):
        return "You're welcome! Ask anytime you need something from your documents."
    if _FAREWELL_PATTERN.fullmatch(normalized):
        return "Goodbye! Your conversation history stays saved here."
    if _ACK_PATTERN.fullmatch(normalized):
        return "Got it — ask away whenever you're ready."
    if _HELP_PATTERN.fullmatch(normalized):
        return (
            "I answer questions using only your workspace documents, with citations "
            "and a confidence score. Upload documents under Documents, then ask — "
            "e.g. “What are the key points?” or compare Hybrid vs Dense retrieval "
            "with Compare retrieval."
        )
    return None


# Assemble the reusable components shared by API and evaluation requests.
class RAGService:
    # Initialize the persistent corpus and the grounded answer graph.
    def __init__(
        self,
        settings: Settings,
        embeddings: EmbeddingProvider | None = None,
        generator: AnswerGenerator | None = None,
        use_memory_saver: bool | None = None,
        vector_store: VectorStore | None = None,
        lexical_store: LexicalStore | None = None,
        checkpointer: BaseCheckpointSaver | None = None,
        provider_store: ProviderStore | None = None,
    ):
        self.settings = settings
        self.provider_store = provider_store
        self.embeddings = embeddings or (
            OpenAIEmbeddingProvider(settings) if settings.openai_api_key else None
        )
        shared_retrieval_configured = bool(settings.qdrant_url and settings.database_url)
        if lexical_store is not None and not shared_retrieval_configured:
            raise ValueError(
                "Qdrant and PostgreSQL must both be configured for shared retrieval."
            )
        self._owns_vector_store = shared_retrieval_configured and vector_store is None
        self._owns_lexical_store = shared_retrieval_configured and lexical_store is None
        self.vector_store = (
            vector_store
            if vector_store is not None
            else (
                VectorStore(
                    settings.qdrant_url,
                    vector_size=settings.qdrant_vector_size,
                )
                if shared_retrieval_configured
                else None
            )
        )
        self.lexical_store = (
            lexical_store
            if lexical_store is not None
            else (
                LexicalStore(settings.database_url)
                if shared_retrieval_configured
                else None
            )
        )
        durable_vector_store = (
            self.vector_store if shared_retrieval_configured else None
        )
        durable_lexical_store = (
            self.lexical_store if shared_retrieval_configured else None
        )
        self.knowledge_base = KnowledgeBase(
            settings,
            self.embeddings,
            vector_store=durable_vector_store,
            lexical_store=durable_lexical_store,
        )
        self.generator = generator or (
            AnswerGenerator(settings) if settings.openai_api_key else None
        )
        reranker = (
            CrossEncoderReranker(settings.reranker_model) if settings.reranker_enabled else None
        )
        self._reranker = reranker
        if checkpointer is not None:
            self._checkpointer = checkpointer
        elif use_memory_saver is not None:
            self._checkpointer = MemorySaver() if use_memory_saver else None
        else:
            postgres_configured = bool(
                settings.database_url
                and make_url(settings.database_url).drivername.startswith(
                    "postgresql"
                )
            )
            self._checkpointer = None if postgres_configured else MemorySaver()
        self._graph_cache: OrderedDict[str, object] = OrderedDict()
        self._graph_lock = threading.Lock()
        self._answer_cache: OrderedDict[tuple, AnswerResponse] = OrderedDict()
        # Roster answers cost ~2 model calls per person, so true repeats reuse
        # the computed table. Keyed narrowly (below) so new questions and new
        # docs always miss and compute fresh — never a fuzzy match.
        self._roster_cache: OrderedDict[tuple, AnswerResponse] = OrderedDict()
        self.retriever = (
            HybridRetriever(
                self.knowledge_base,
                self.embeddings,
                settings,
                reranker,
                vector_store=durable_vector_store,
                lexical_store=durable_lexical_store,
            )
            if self.embeddings is not None
            else None
        )
        self.graph = (
            build_graph(
                self.retriever,
                self.generator,
                settings,
                use_memory_saver=False,
                checkpointer=self._checkpointer,
            )
            if self.retriever is not None and self.generator is not None
            else None
        )

    # Reuse model clients and a graph per credential without retaining plaintext keys.
    def selection(self) -> ProviderSelection:
        store = getattr(self, "provider_store", None)
        if store is not None:
            return store.read(self.settings)
        return default_selection(self.settings)

    def clear_graph_cache(self) -> None:
        with self._graph_lock:
            self._graph_cache.clear()
            self._answer_cache.clear()
            self._roster_cache.clear()

    def _graph_for_key(
        self,
        api_key: str | None,
        selection: ProviderSelection | None = None,
        chat_key: str | None = None,
        emb_key: str | None = None,
    ):
        sel = selection or self.selection()
        resolved_chat_key = chat_key or api_key
        resolved_emb_key = emb_key or api_key
        if resolved_chat_key is None:
            if self.graph is None:
                raise RuntimeError("An OpenAI API key must be configured for this account.")
            return self.graph
        if (
            resolved_chat_key == self.settings.openai_api_key
            and resolved_emb_key == self.settings.openai_api_key
            and self.graph is not None
        ):
            return self.graph
        import json as _json

        scope = _json.dumps(
            {
                "chat": [sel.chat.provider, sel.chat.model, sel.chat.base_url],
                "emb": [sel.embeddings.provider, sel.embeddings.model, sel.embeddings.base_url],
                "ck": hashlib.sha256((resolved_chat_key or "").encode()).hexdigest(),
                "ek": hashlib.sha256((resolved_emb_key or "").encode()).hexdigest(),
            },
            sort_keys=True,
        )
        cache_key = hashlib.sha256(scope.encode("utf-8")).hexdigest()
        with self._graph_lock:
            graph = self._graph_cache.get(cache_key)
            if graph is not None:
                self._graph_cache.move_to_end(cache_key)
                return graph
            embeddings = OpenAIEmbeddingProvider(
                self.settings,
                resolved_emb_key,
                model=sel.embeddings.model,
                base_url=sel.embeddings.base_url,
            )
            generator = AnswerGenerator(
                self.settings,
                resolved_chat_key,
                provider=sel.chat.provider,
                model=sel.chat.model,
                base_url=sel.chat.base_url,
            )
            retriever = HybridRetriever(
                self.knowledge_base,
                embeddings,
                self.settings,
                self._reranker,
                vector_store=(
                    self.vector_store
                    if self.settings.qdrant_url and self.settings.database_url
                    else None
                ),
                lexical_store=(
                    self.lexical_store
                    if self.settings.qdrant_url and self.settings.database_url
                    else None
                ),
            )
            graph = build_graph(
                retriever,
                generator,
                self.settings,
                use_memory_saver=False,
                checkpointer=self._checkpointer,
            )
            self._graph_cache[cache_key] = graph
            if len(self._graph_cache) > 64:
                self._graph_cache.popitem(last=False)
            return graph

    def close(self) -> None:
        if self._owns_lexical_store and self.lexical_store is not None:
            self.lexical_store.close()
        if self._owns_vector_store and self.vector_store is not None:
            self.vector_store.close()

    @property
    def answer_cache_enabled(self) -> bool:
        return self._checkpointer is None

    @property
    def answer_cache_index_version(self) -> str:
        return self.knowledge_base.snapshot().generation

    def delete_conversation_checkpoint(
        self, access_context: AccessContext, conversation_id: UUID
    ) -> None:
        if self._checkpointer is not None:
            for variant in (None, "hybrid-compare", "dense-compare"):
                self._checkpointer.delete_thread(
                    conversation_thread_id(
                        access_context, conversation_id, variant
                    )
                )

    # Run the graph with a stable checkpoint thread and return a typed response.
    def ask(
        self,
        question: str,
        retrieval_mode: str = "hybrid",
        thread_id: str = "chat_session_1",
        access_context: AccessContext | None = None,
        api_key: str | None = None,
        conversation_id: UUID | None = None,
        checkpoint_variant: str | None = None,
        selection: ProviderSelection | None = None,
        chat_key: str | None = None,
        emb_key: str | None = None,
        fast: bool = False,
    ) -> AnswerResponse:
        direct = small_talk_reply(question)
        if direct is not None:
            return AnswerResponse(
                question=question,
                answer=direct,
                retrieval_mode=retrieval_mode,
                citations=[],
                retrieved_chunks=[],
                confidence=1.0,
                confidence_breakdown={
                    "retrieval_confidence": 1.0,
                    "citation_coverage": 1.0,
                    "answer_completeness": 1.0,
                },
                insufficient_context=False,
                documents_to_check=[],
                thread_id=thread_id,
                conversation_id=conversation_id,
            )
        if conversation_id is not None and access_context is not None:
            checkpoint_id = conversation_thread_id(
                access_context, conversation_id, checkpoint_variant
            )
            thread_id = checkpoint_id
        else:
            checkpoint_id = thread_id
        if access_context is not None and conversation_id is None:
            checkpoint_id = hashlib.sha256(
                f"{access_context.workspace_id}:{access_context.user_id}:{thread_id}".encode()
            ).hexdigest()
        initial = AnswerState(
            question=question,
            thread_id=thread_id,
            retrieval_mode=retrieval_mode,
            fast=fast,
        )
        cache_key: tuple | None = None
        if conversation_id is None and access_context is not None:
            # Stateless repeats are served from a bounded in-memory cache so a
            # re-asked question costs zero model calls. Conversations always run
            # the graph so checkpoint history stays correct.
            sel = selection or self.selection()
            scope = (
                question.strip(),
                retrieval_mode,
                fast,
                access_context.workspace_id,
                access_context.user_id,
                tuple(sorted(access_context.roles)),
                sel.chat.provider,
                sel.chat.model,
                sel.embeddings.provider,
                sel.embeddings.model,
                self.knowledge_base.snapshot().generation,
            )
            cached = self._answer_cache.get(scope)
            if cached is not None:
                self._answer_cache.move_to_end(scope)
                return cached.model_copy(update={"thread_id": thread_id})
            cache_key = scope
        graph = self._graph_for_key(api_key, selection, chat_key, emb_key)
        configurable: dict[str, object] = {"thread_id": checkpoint_id}
        if access_context is not None:
            configurable["access_context"] = access_context.model_dump(mode="json")
        result = graph.invoke(
            initial,
            config={"configurable": configurable},
        )
        state = AnswerState.model_validate(result)
        answered_fast = bool(getattr(state, "fast", False) or fast)
        response = AnswerResponse(
            question=state.question,
            answer=state.answer,
            retrieval_mode=state.retrieval_mode,
            citations=state.citation_checks,
            retrieved_chunks=state.retrieved_chunks,
            confidence=state.confidence,
            confidence_breakdown={
                "retrieval_confidence": state.retrieval_confidence,
                "citation_coverage": state.citation_coverage,
                "answer_completeness": state.answer_completeness,
            },
            insufficient_context=state.insufficient_context,
            documents_to_check=state.documents_to_check,
            thread_id=state.thread_id,
            conversation_id=conversation_id,
            verified=not answered_fast,
        )
        if cache_key is not None:
            self._answer_cache[cache_key] = response
            while len(self._answer_cache) > 128:
                self._answer_cache.popitem(last=False)
        return response

    @staticmethod
    def normalize_roster_question(question: str) -> str:
        """Canonical form for roster cache keys: case/punct/space-insensitive."""
        text = (question or "").casefold()
        text = re.sub(r"[^a-z0-9 ]", " ", text)
        return re.sub(r"\s+", " ", text).strip()

    # Cached roster: same canonical question + same corpus generation + same
    # user/workspace/models → reuse the table with zero model calls. Anything
    # else (new wording, new docs, new user, new models) misses and recomputes.
    def ask_roster(
        self,
        question: str,
        *,
        selection: ProviderSelection,
        chat_key: str,
        emb_key: str,
        access_context: AccessContext | None = None,
    ) -> AnswerResponse:
        from rag_pipeline.roster import build_roster_answer

        normalized = self.normalize_roster_question(question)
        scope: tuple = (
            normalized,
            access_context.workspace_id if access_context else "",
            access_context.user_id if access_context else "",
            tuple(sorted(access_context.roles)) if access_context else (),
            selection.chat.provider,
            selection.chat.model,
            selection.chat.base_url,
            selection.embeddings.provider,
            selection.embeddings.model,
            selection.embeddings.base_url,
            self.knowledge_base.snapshot().generation,
        )
        cached = self._roster_cache.get(scope)
        if cached is not None:
            self._roster_cache.move_to_end(scope)
            # Echo the user's actual phrasing; the table itself is unchanged.
            return cached.model_copy(update={"question": question})
        answer = build_roster_answer(
            question,
            settings=self.settings,
            selection=selection,
            chat_key=chat_key,
            emb_key=emb_key,
            knowledge_base=self.knowledge_base,
            access_context=access_context,
        )
        # Only reusable tables are cached — abstentions ("no names found")
        # recompute next time in case docs changed without a generation bump.
        if not answer.insufficient_context and answer.citations:
            self._roster_cache[scope] = answer
            while len(self._roster_cache) > 32:
                self._roster_cache.popitem(last=False)
        return answer
