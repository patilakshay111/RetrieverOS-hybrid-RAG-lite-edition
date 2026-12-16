"""Workspace export/import: a restore into an empty data dir answers from the same chunks."""

import io
import zipfile

import pytest
from fastapi.testclient import TestClient

from rag_pipeline.backup import export_workspace, import_workspace
from rag_pipeline.conversations import ConversationStore
from rag_pipeline.retrieval import HybridRetriever
from rag_pipeline.storage import KnowledgeBase

from test_multi_doc import KeywordEmbeddings, _settings
from test_multi_doc import _scope as _read_scope

DOCUMENTS = {
    "resume.txt": b"Akshay is a python developer. Python asyncio and FastAPI expert.",
    "design.txt": b"Priya is a product designer. Figma design systems and UX research.",
}


def _scope():
    scope = _read_scope()
    return scope.model_copy(update={"permissions": scope.permissions | {"documents:update"}})


def _knowledge(path, documents=()):
    knowledge = KnowledgeBase(_settings(path), KeywordEmbeddings())
    for name, content in dict(documents).items():
        knowledge.ingest(name, content, "recursive", _scope(), ["employee"], KeywordEmbeddings())
    return knowledge


def _search(knowledge, path):
    retriever = HybridRetriever(knowledge, KeywordEmbeddings(), _settings(path), None)
    chunks, _ = retriever.search("python developer", "hybrid", _scope())
    return [(item.chunk.chunk_id, item.chunk.source, item.chunk.text) for item in chunks]


def _store(path):
    return ConversationStore(f"sqlite:///{path}/chat.db")


def test_round_trip_restores_documents_citations_and_conversations(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    source = _knowledge(tmp_path / "a", DOCUMENTS)
    source_chat = _store(tmp_path / "a")
    conversation = source_chat.create(_scope(), "Hiring")
    source_chat.add_message(_scope(), conversation.conversation_id, "user", "Who knows Python?")

    backup = export_workspace(source, source_chat, _scope())
    target = _knowledge(tmp_path / "b")
    target_chat = _store(tmp_path / "b")
    result = import_workspace(target, target_chat, _scope(), backup)

    assert (result.documents, result.conversations) == (2, 1)
    assert _search(target, tmp_path / "b") == _search(source, tmp_path / "a")
    assert target_chat.list_messages(_scope(), conversation.conversation_id)[0].text == (
        "Who knows Python?"
    )
    # Reloading from disk and importing twice must not duplicate anything.
    assert import_workspace(target, target_chat, _scope(), backup).conversations == 0
    assert len(_knowledge(tmp_path / "b").snapshot().chunks) == len(source.snapshot().chunks)


def test_export_stays_inside_the_workspace(tmp_path):
    knowledge = _knowledge(tmp_path, DOCUMENTS)
    other = _scope().model_copy(update={"workspace_id": "ws2"})
    knowledge.ingest(
        "secret.txt", b"finance secret", "recursive", other, ["employee"], KeywordEmbeddings()
    )

    with zipfile.ZipFile(io.BytesIO(export_workspace(knowledge, None, _scope()))) as archive:
        content = b"".join(archive.read(name) for name in archive.namelist())

    assert b"secret" not in content


@pytest.mark.parametrize("member", ["raw", "vectors.f32", "manifest.json"])
def test_tampered_backup_changes_nothing(tmp_path, member):
    (tmp_path / "b").mkdir()
    backup = export_workspace(_knowledge(tmp_path / "a", DOCUMENTS), None, _scope())
    damaged = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(backup)) as old, zipfile.ZipFile(damaged, "w") as new:
        for name in old.namelist():
            new.writestr(name, b"tampered" if name.startswith(member) else old.read(name))
    target = _knowledge(tmp_path / "b")

    with pytest.raises(ValueError):
        import_workspace(target, None, _scope(), damaged.getvalue())
    assert target.snapshot().documents == {}


def test_export_then_import_over_http(tmp_path):
    from rag_pipeline.api import create_app  # reads the environment on import

    def client(path):
        return TestClient(create_app(_settings(path)))

    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    seeded = KnowledgeBase(_settings(tmp_path / "a"), KeywordEmbeddings())
    local = _scope().model_copy(update={"user_id": "local", "workspace_id": "local"})
    seeded.ingest(
        "resume.txt", DOCUMENTS["resume.txt"], "recursive", local, ["employee"], KeywordEmbeddings()
    )

    with client(tmp_path / "a") as source:
        exported = source.get("/v1/workspace/export")
    with client(tmp_path / "b") as target:
        imported = target.post("/v1/workspace/import", files={"file": ("b.zip", exported.content)})
        listed = target.get("/v1/documents")
        rejected = target.post("/v1/workspace/import", files={"file": ("b.zip", b"not a zip")})

    assert (exported.status_code, imported.status_code, rejected.status_code) == (200, 200, 422)
    assert [item["source"] for item in listed.json()] == ["resume.txt"]
