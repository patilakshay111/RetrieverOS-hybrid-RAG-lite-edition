# roster.py: build a cited character roster for narrative documents.
#
# A single top-K retrieval cannot cover a whole cast, so roster building runs
# in three stages: (1) a wide exhaustive sweep finds candidate passages,
# (2) one structured call extracts every distinct person named in them,
# (3) each name gets its own targeted retrieval plus a 1-2 line grounded
# profile. The profiles assemble into one markdown table whose [n] citations
# point at a single combined evidence list, which then goes through the
# standard batch citation check.

from __future__ import annotations

from pydantic import BaseModel, Field

from rag_pipeline.config import Settings
from rag_pipeline.embeddings import OpenAIEmbeddingProvider
from rag_pipeline.generation import AnswerGenerator
from rag_pipeline.models import AccessContext, AnswerResponse, RetrievedChunk
from rag_pipeline.providers import ProviderSelection
from rag_pipeline.retrieval import HybridRetriever
from rag_pipeline.storage import KnowledgeBase


MAX_ROSTER_NAMES = 12
PER_NAME_TOP_K = 3
EXTRACTION_CHAR_BUDGET = 4500


# Phrases that ask for the whole cast, not one person. Normal chat matches
# these automatically and runs the roster pipeline — no separate button needed.
ROSTER_PATTERNS = (
    r"\blist\b.{0,40}\b(all|every)\b.{0,40}\b(characters?|persons?|people|names?)\b",
    r"\b(all|every)\b.{0,40}\b(characters?|persons?|people|names?)\b.{0,20}\b(in|of|from)\b",
    r"\bwho are\b.{0,40}\b(characters?|persons?|people|names?)\b",
    r"\b(name|show|give|tell me)\b.{0,30}\b(all|every)\b.{0,30}\b(characters?|persons?|people|names?)\b",
    r"\bcharacter\b.{0,15}\b(roster|list|table)\b",
    r"\bcast of characters\b",
    r"\bbuild\b.{0,15}\broster\b",
    r"\bcharacter roster\b",
)


def is_roster_request(question: str) -> bool:
    """True when the user wants the whole cast, not a single fact.

    Single-person questions ("who is Radhika?") return False — those stay on
    the fast single-retrieval path. Plural / list-style questions return True.
    """
    import re

    text = f" {(question or '').casefold()} "
    # "who is X?" / "what is X?" targets one person — never a roster.
    if re.search(r"\bwho\s+is\b|\bwhat\s+is\b|\btell me about\b", text):
        return False
    return any(re.search(pattern, text) for pattern in ROSTER_PATTERNS)


class RosterNames(BaseModel):
    """Every distinct person or character named in the passages."""

    names: list[str] = Field(default_factory=list)


class RosterProfile(BaseModel):
    """One grounded character profile."""

    name: str
    role: str
    summary: str


def clean_names(names: list[str], limit: int = MAX_ROSTER_NAMES) -> list[str]:
    """Deduplicate (case-insensitive), drop empties, and cap the roster size."""
    seen: set[str] = set()
    cleaned: list[str] = []
    for name in names:
        normalized = " ".join(str(name).split())
        if not normalized or len(normalized) > 80:
            continue
        key = normalized.casefold()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(normalized)
        if len(cleaned) >= limit:
            break
    return cleaned


def build_roster_answer(
    question: str,
    *,
    settings: Settings,
    selection: ProviderSelection,
    chat_key: str,
    emb_key: str,
    knowledge_base: KnowledgeBase,
    access_context: AccessContext | None = None,
) -> AnswerResponse:
    """Run the three-stage roster pipeline and return a cited markdown table."""
    embeddings = OpenAIEmbeddingProvider(
        settings,
        emb_key,
        model=selection.embeddings.model,
        base_url=selection.embeddings.base_url,
    )
    retriever = HybridRetriever(knowledge_base, embeddings, settings, None)
    generator = AnswerGenerator(
        settings,
        chat_key,
        provider=selection.chat.provider,
        model=selection.chat.model,
        base_url=selection.chat.base_url,
    )
    discovery_query = (
        "List every distinct character and person named in these documents. "
        + (question or "")
    ).strip()
    wide, retrieval_confidence = retriever.search(discovery_query, "hybrid", access_context)
    if not wide:
        return AnswerResponse(
            question=question or "Build a character roster",
            answer="I couldn't find any named characters in the indexed documents.",
            retrieval_mode="hybrid",
            citations=[],
            retrieved_chunks=[],
            confidence=0.0,
            confidence_breakdown={
                "retrieval_confidence": 0.0,
                "citation_coverage": 0.0,
                "answer_completeness": 0.0,
            },
            insufficient_context=True,
            documents_to_check=[],
            thread_id="roster",
            conversation_id=None,
            verified=True,
        )
    corpus = "\n\n".join(
        f"[{rank}] {item.chunk.text[:400]}" for rank, item in enumerate(wide, start=1)
    )[:EXTRACTION_CHAR_BUDGET]
    names_verdict = generator.client.with_structured_output(RosterNames).invoke(
        "List every distinct person or named character mentioned in the passages "
        "below. Return given names exactly as written; merge obvious duplicates. "
        "Return an empty list if no people are named.\n\nPassages:\n" + corpus
    )
    names = clean_names(names_verdict.names if isinstance(names_verdict, RosterNames) else [])
    if not names:
        return AnswerResponse(
            question=question or "Build a character roster",
            answer="I reviewed the retrieved passages but found no named characters to profile.",
            retrieval_mode="hybrid",
            citations=[],
            retrieved_chunks=[item for item in wide],
            confidence=round(max(0.0, min(1.0, retrieval_confidence * 0.4)), 4),
            confidence_breakdown={
                "retrieval_confidence": retrieval_confidence,
                "citation_coverage": 0.0,
                "answer_completeness": 0.0,
            },
            insufficient_context=True,
            documents_to_check=sorted({item.chunk.source for item in wide}),
            thread_id="roster",
            conversation_id=None,
            verified=True,
        )

    evidence: list[RetrievedChunk] = []
    evidence_ids: set[str] = set()
    rows: list[tuple[RosterProfile, list[int]]] = []
    for name in names:
        found, _ = retriever.search(name, "hybrid", access_context)
        top = found[:PER_NAME_TOP_K]
        if not top:
            continue
        numbered: list[tuple[int, str]] = []
        for item in top:
            if item.chunk.chunk_id not in evidence_ids:
                evidence_ids.add(item.chunk.chunk_id)
                evidence.append(item)
            number = next(
                index for index, entry in enumerate(evidence, start=1)
                if entry.chunk.chunk_id == item.chunk.chunk_id
            )
            numbered.append((number, item.chunk.text))
        context = "\n".join(f"[{number}] {text}" for number, text in numbered)
        profile = generator.client.with_structured_output(RosterProfile).invoke(
            f"Write a short grounded profile for the character {name!r} using only "
            "the evidence below. Give the full name exactly as written in the "
            "evidence. State the role (protagonist, antagonist, or supporting) "
            "only if the evidence supports it, otherwise say the role is unclear. "
            "Then give a 1-2 sentence summary: who they are, what they do, and "
            "why they matter. Cite every factual claim with its block number. "
            "Never invent details, motives, or relationships.\n\nEvidence:\n" + context
        )
        if not isinstance(profile, RosterProfile) or not profile.summary.strip():
            continue
        rows.append((profile, [number for number, _ in numbered]))

    if not rows:
        return AnswerResponse(
            question=question or "Build a character roster",
            answer="I found names but could not gather enough evidence to profile anyone.",
            retrieval_mode="hybrid",
            citations=[],
            retrieved_chunks=evidence,
            confidence=round(max(0.0, min(1.0, retrieval_confidence * 0.4)), 4),
            confidence_breakdown={
                "retrieval_confidence": retrieval_confidence,
                "citation_coverage": 0.0,
                "answer_completeness": 0.0,
            },
            insufficient_context=True,
            documents_to_check=sorted({item.chunk.source for item in evidence}),
            thread_id="roster",
            conversation_id=None,
            verified=True,
        )

    table_lines = ["| Character | Role | Summary | Sources |", "|---|---|---|---|"]
    for profile, numbers in rows:
        table_lines.append(
            f"| **{profile.name}** | {profile.role} | {profile.summary} "
            f"| {', '.join(f'[{number}]' for number in numbers)} |"
        )
    answer = (
        "Here is the character roster grounded in the retrieved passages:\n\n"
        + "\n".join(table_lines)
    )
    for rank, item in enumerate(evidence, start=1):
        evidence[rank - 1] = item.model_copy(update={"rank": rank})
    checks = generator.verify_citations(answer, evidence)
    coverage = generator.citation_coverage(checks)
    confidence = round(max(0.0, min(1.0, 0.4 * retrieval_confidence + 0.6 * coverage)), 4)
    return AnswerResponse(
        question=question or "Build a character roster",
        answer=answer,
        retrieval_mode="hybrid",
        citations=checks,
        retrieved_chunks=evidence,
        confidence=confidence,
        confidence_breakdown={
            "retrieval_confidence": retrieval_confidence,
            "citation_coverage": coverage,
            "answer_completeness": coverage,
        },
        insufficient_context=False,
        documents_to_check=sorted({item.chunk.source for item in evidence}),
        thread_id="roster",
        conversation_id=None,
        verified=True,
    )
