"""Semantic chunking must produce passages, not sentence confetti."""

import numpy as np

from rag_pipeline.chunking import chunk_sections
from rag_pipeline.documents import DocumentSection


def _alternating_embeddings(texts):
    vectors = []
    for index, _ in enumerate(texts):
        vectors.append([1.0, 0.0] if index % 2 == 0 else [0.0, 1.0])
    return np.asarray(vectors, dtype=np.float32)


def test_semantic_split_keeps_substantial_groups():
    sections = [
        DocumentSection(
            "Chapter",
            " ".join(f"Sentence number {index} carries the story forward." for index in range(20)),
        )
    ]
    chunks = chunk_sections(
        sections, "semantic", 900, 0, 0.72, _alternating_embeddings
    )
    # Adjacent sentences always disagree here; without a minimum group size
    # this degenerate input becomes 20 one-sentence fragments.
    assert len(chunks) <= 6
    assert all(len(chunk.text) >= 150 for chunk in chunks)


def test_semantic_split_still_separates_distinct_topics():
    sections = [
        DocumentSection(
            "Chapter",
            " ".join(
                ["The ancient dragon ruled the misty mountains alone."] * 12
                + ["Quantum circuits need cold dilution fridges to work."] * 12
            ),
        )
    ]

    def _topic_embeddings(texts):
        vectors = []
        for text in texts:
            if "dragon" in text:
                vectors.append([1.0, 0.0, 0.0])
            else:
                vectors.append([0.0, 1.0, 0.0])
        return np.asarray(vectors, dtype=np.float32)

    chunks = chunk_sections(
        sections, "semantic", 900, 0, 0.72, _topic_embeddings
    )
    assert len(chunks) >= 2
