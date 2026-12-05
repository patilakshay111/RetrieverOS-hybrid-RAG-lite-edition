"""Character roster pipeline: extract names, profile each, cite everything."""

import re
from types import SimpleNamespace

from rag_pipeline.generation import CitationBatchVerdict, CitationVerdict
from rag_pipeline.models import AccessContext
from rag_pipeline.roster import build_roster_answer, clean_names
from test_multi_doc import KeywordEmbeddings


def _settings(tmp_path):
    from rag_pipeline.config import Settings

    base = Settings.from_env()
    return base.__class__(**{**base.__dict__, "data_dir": tmp_path})


def _scope():
    return AccessContext(
        user_id="u1",
        workspace_id="ws1",
        roles=frozenset({"admin"}),
        permissions=frozenset(
            {"documents:read", "documents:query", "documents:upload", "documents:update"}
        ),
        platform_admin=False,
    )


def test_clean_names_dedupes_and_caps():
    assert clean_names(["  Radhika ", "radhika", "", "Debu", "x" * 200]) == [
        "Radhika",
        "Debu",
    ]
    assert len(clean_names([f"Person {index}" for index in range(50)])) == 12


def test_is_roster_request_matches_whole_cast_only():
    from rag_pipeline.roster import is_roster_request

    assert is_roster_request("List all people mentioned in these files") is True
    assert is_roster_request("Who are the main people in these files?") is True
    assert is_roster_request("Build a roster") is True
    assert is_roster_request("Give me every name with a short summary") is True
    # Single-person questions stay on the normal single-answer path.
    assert is_roster_request("Who is the project lead?") is False
    assert is_roster_request("Tell me about the second person") is False
    assert is_roster_request("What is the total budget?") is False


def test_roster_cache_reuses_identical_repeats_only(tmp_path, monkeypatch):
    """Cache hits exact repeats; new wording, users, or docs recompute."""
    from rag_pipeline.models import AnswerResponse, CitationCheck
    from rag_pipeline.service import RAGService

    settings = _settings(tmp_path)
    scope = _scope()
    service = RAGService(settings, embeddings=KeywordEmbeddings())
    service.knowledge_base.ingest(
        "notes.txt",
        b"Ana leads the project. Ben writes the docs.",
        "recursive",
        scope,
        ["employee"],
        KeywordEmbeddings(),
    )
    calls = {"count": 0}

    def fake_build(question, **kwargs):
        calls["count"] += 1
        return AnswerResponse(
            question=question,
            answer=f"TABLE v{calls['count']}",
            retrieval_mode="hybrid",
            citations=[
                CitationCheck(
                    claim="Ana leads.",
                    citation_number=1,
                    source="notes.txt",
                    verified=True,
                    rationale="Cited.",
                )
            ],
            retrieved_chunks=[],
            confidence=0.9,
            confidence_breakdown={
                "retrieval_confidence": 0.9,
                "citation_coverage": 0.9,
                "answer_completeness": 0.9,
            },
            insufficient_context=False,
            documents_to_check=["notes.txt"],
            thread_id="roster",
            conversation_id=None,
        )

    monkeypatch.setattr("rag_pipeline.roster.build_roster_answer", fake_build)
    from rag_pipeline.providers import default_selection

    selection = default_selection(settings)
    first = service.ask_roster(
        "List all people mentioned",
        selection=selection,
        chat_key="k",
        emb_key="k",
        access_context=scope,
    )
    # Same meaning, different case/punctuation → cache hit, zero new calls.
    second = service.ask_roster(
        "list all people mentioned!",
        selection=selection,
        chat_key="k",
        emb_key="k",
        access_context=scope,
    )
    assert calls["count"] == 1
    assert second.answer == first.answer
    assert second.question == "list all people mentioned!"
    # A genuinely different question → cache miss, recompute.
    service.ask_roster(
        "Give me every name with a short summary",
        selection=selection,
        chat_key="k",
        emb_key="k",
        access_context=scope,
    )
    assert calls["count"] == 2
    # A different user → cache miss, recompute (no cross-user leakage).
    other = scope.model_copy(update={"user_id": "u2"})
    service.ask_roster(
        "List all people mentioned",
        selection=selection,
        chat_key="k",
        emb_key="k",
        access_context=other,
    )
    assert calls["count"] == 3
    # New docs bump the index generation → cache miss, recompute.
    service.knowledge_base.ingest(
        "more.txt",
        b"Cara reviews the budget.",
        "recursive",
        scope,
        ["employee"],
        KeywordEmbeddings(),
    )
    service.ask_roster(
        "List all people mentioned",
        selection=selection,
        chat_key="k",
        emb_key="k",
        access_context=scope,
    )
    assert calls["count"] == 4


class _FakeStructured:
    def __init__(self, fn):
        self._fn = fn

    def invoke(self, prompt):
        return self._fn(prompt)


class _FakeClient:
    def __init__(self, names, profiles):
        self._names = names
        self._profiles = list(profiles)

    def with_structured_output(self, cls):
        from rag_pipeline.roster import RosterNames

        if cls is RosterNames:

            def answer(_prompt):
                from rag_pipeline.roster import RosterNames as RN

                return RN(names=list(self._names))

            return _FakeStructured(answer)
        if cls.__name__ == "RosterProfile":

            def profile(_prompt):
                name, role, summary = self._profiles.pop(0)
                from rag_pipeline.roster import RosterProfile as RP

                return RP(name=name, role=role, summary=summary)

            return _FakeStructured(profile)
        if cls.__name__ == "CitationBatchVerdict":

            def batch(prompt):
                count = len(re.findall(r"^Claim \d+", prompt, re.MULTILINE))

                from rag_pipeline.generation import CitationBatchVerdict as CB

                return CB(
                    results=[
                        CitationVerdict(supported=True, rationale="Supported.")
                        for _ in range(count)
                    ]
                )

            return _FakeStructured(batch)
        raise AssertionError(f"unexpected structured model {cls}")


def _service_graph(monkeypatch, names, profiles):
    import rag_pipeline.roster as roster_module
    from rag_pipeline.generation import AnswerGenerator, CitationBatchVerdict, CitationVerdict
    from test_multi_doc import KeywordEmbeddings

    def fake_init(self, settings, api_key=None, provider=None, model=None, base_url=None):
        self.client = _FakeClient(names, profiles)

        class BatchJudge:
            def invoke(self, prompt):
                import re as _re

                count = len(_re.findall(r"^Claim \d+", prompt, _re.MULTILINE))
                return CitationBatchVerdict(
                    results=[
                        CitationVerdict(supported=True, rationale="Supported.")
                        for _ in range(count)
                    ]
                )

        self.citation_batch_judge = BatchJudge()

    def fake_embeddings(settings, api_key=None, model=None, base_url=None):
        return KeywordEmbeddings()

    monkeypatch.setattr(AnswerGenerator, "__init__", fake_init)
    monkeypatch.setattr(roster_module, "OpenAIEmbeddingProvider", fake_embeddings)


def test_roster_builds_cited_table(tmp_path, monkeypatch):
    from rag_pipeline.storage import KnowledgeBase

    settings = _settings(tmp_path)
    scope = _scope()
    knowledge_base = KnowledgeBase(settings, KeywordEmbeddings())
    knowledge_base.ingest(
        "book.txt",
        b"Radhika Mehta is the heroine. She works at a bank in Mumbai. "
        b"Debu is her boyfriend. Debu plays guitar.",
        "recursive",
        scope,
        ["employee"],
        KeywordEmbeddings(),
    )
    _service_graph(
        monkeypatch,
        ["Radhika Mehta", "Debu"],
        [
            ("Radhika Mehta", "protagonist", "Banker from Mumbai [1]."),
            ("Debu", "supporting", "The boyfriend who plays guitar [1]."),
        ],
    )
    from rag_pipeline.providers import default_selection

    answer = build_roster_answer(
        "List all characters",
        settings=settings,
        selection=default_selection(settings),
        chat_key="k",
        emb_key="k",
        knowledge_base=knowledge_base,
        access_context=scope,
    )
    assert "Radhika Mehta" in answer.answer
    assert "Debu" in answer.answer
    assert "|" in answer.answer  # markdown table
    assert len(answer.citations) > 0
    assert all(item.verified for item in answer.citations)
    assert not answer.insufficient_context


def test_roster_abstains_when_no_names_found(tmp_path, monkeypatch):
    from rag_pipeline.storage import KnowledgeBase

    settings = _settings(tmp_path)
    scope = _scope()
    knowledge_base = KnowledgeBase(settings, KeywordEmbeddings())
    knowledge_base.ingest(
        "notes.txt",
        b"Python is a programming language used for automation.",
        "recursive",
        scope,
        ["employee"],
        KeywordEmbeddings(),
    )
    _service_graph(monkeypatch, [], [])
    from rag_pipeline.providers import default_selection

    answer = build_roster_answer(
        "List all characters",
        settings=settings,
        selection=default_selection(settings),
        chat_key="k",
        emb_key="k",
        knowledge_base=knowledge_base,
        access_context=scope,
    )
    assert answer.insufficient_context is True
