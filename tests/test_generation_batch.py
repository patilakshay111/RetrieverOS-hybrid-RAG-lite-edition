"""Batched citation judging (one model call) and stateless answer caching."""

from collections import OrderedDict
from threading import Lock
from types import SimpleNamespace

from rag_pipeline.generation import AnswerGenerator, CitationVerdict
from rag_pipeline.models import AnswerState, Chunk, RetrievedChunk, WorkspaceAccessContext
from rag_pipeline.service import RAGService, default_selection


def _chunk(text="The service retains logs for 30 days.", source="policy.md"):
    return RetrievedChunk(
        chunk=Chunk(
            chunk_id="one",
            text=text,
            source=source,
            source_sha256="a" * 64,
            chunk_index=0,
            chunking_strategy="recursive",
            character_count=len(text),
        ),
        rank=1,
    )


def test_verify_citations_judges_all_claims_in_one_call():
    from rag_pipeline.generation import CitationBatchVerdict

    generator = AnswerGenerator.__new__(AnswerGenerator)
    calls = []

    class BatchJudge:
        def invoke(self, prompt):
            calls.append(prompt)
            return CitationBatchVerdict(
                results=[
                    CitationVerdict(supported=True, rationale="Supported."),
                    CitationVerdict(supported=False, rationale="Not in evidence."),
                ]
            )

    generator.citation_batch_judge = BatchJudge()
    generator.citation_judge = None
    chunks = [_chunk(), _chunk("Batteries are included.", "manual.md")]
    chunks[1].chunk.chunk_id = "two"
    checks = generator.verify_citations(
        "Logs are kept for 30 days [1]. Batteries are free [2].",
        chunks,
    )
    assert len(calls) == 1
    assert [item.verified for item in checks] == [True, False]
    assert [item.citation_number for item in checks] == [1, 2]


def test_verify_citations_falls_back_when_batch_is_malformed():
    generator = AnswerGenerator.__new__(AnswerGenerator)
    batch_calls = []
    single_calls = []

    class BatchJudge:
        def invoke(self, prompt):
            batch_calls.append(prompt)
            return ["not-a-verdict"]

    class SingleJudge:
        def invoke(self, prompt):
            single_calls.append(prompt)
            return CitationVerdict(supported=True, rationale="Supported.")

    generator.citation_batch_judge = BatchJudge()
    generator.citation_judge = SingleJudge()
    chunks = [_chunk()]
    checks = generator.verify_citations("Logs are kept for 30 days [1].", chunks)
    assert len(batch_calls) == 1
    assert len(single_calls) == 1
    assert [item.verified for item in checks] == [True]


def test_stateless_repeat_questions_hit_in_memory_cache():
    from rag_pipeline.config import Settings

    settings = Settings.from_env()
    service = RAGService.__new__(RAGService)
    service.settings = settings
    service.provider_store = None
    service.knowledge_base = SimpleNamespace(
        snapshot=lambda: SimpleNamespace(generation="gen-1")
    )
    service._checkpointer = None
    service._graph_cache = OrderedDict()
    service._answer_cache = OrderedDict()
    service._graph_lock = Lock()
    service._reranker = None

    invocations = []

    class FakeGraph:
        def invoke(self, initial, config):
            invocations.append(initial.question)
            return {
                "question": initial.question,
                "answer": "Grounded answer.",
                "thread_id": initial.thread_id,
                "retrieval_mode": initial.retrieval_mode,
                "retrieved_chunks": [],
                "citation_checks": [],
                "confidence": 0.9,
                "retrieval_confidence": 0.9,
                "citation_coverage": 1.0,
                "answer_completeness": 1.0,
                "insufficient_context": False,
                "documents_to_check": [],
            }

    service._graph_for_key = lambda *args, **kwargs: FakeGraph()  # noqa: E731
    scope = WorkspaceAccessContext(
        user_id="u", workspace_id="w", roles=frozenset(), permissions=frozenset()
    )
    first = service.ask("same question", "hybrid", "t1", scope, "key")
    second = service.ask("same question", "hybrid", "t2", scope, "key")
    assert len(invocations) == 1
    assert first.answer == second.answer == "Grounded answer."
    assert second.thread_id == "t2"
