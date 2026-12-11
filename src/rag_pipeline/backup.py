# backup.py: exports one workspace to a zip file and restores it

import hashlib
import io
import json
import zipfile
from datetime import datetime
from typing import Literal
from uuid import UUID

import numpy as np
from pydantic import BaseModel, Field, ValidationError

from rag_pipeline.conversations import ConversationStore
from rag_pipeline.models import AccessContext, Chunk, DocumentInfo
from rag_pipeline.storage import KnowledgeBase

FORMAT_VERSION = 1
MAX_BACKUP_BYTES = 200 * 1024 * 1024
MAX_UNPACKED_BYTES = 500 * 1024 * 1024
MANIFEST = "manifest.json"
VECTORS = "vectors.f32"
KEY_WARNING = "Provider API keys are not included. Add them again after restoring."


class BackupMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=16000)
    created_at: datetime


class BackupConversation(BaseModel):
    conversation_id: UUID
    title: str = Field(min_length=1, max_length=160)
    created_at: datetime
    updated_at: datetime
    messages: list[BackupMessage]


class Manifest(BaseModel):
    format_version: int
    dimension: int = Field(ge=0)
    documents: list[DocumentInfo]
    chunks: list[Chunk]
    conversations: list[BackupConversation]


class RestoreResult(BaseModel):
    documents: int
    chunks: int
    conversations: int
    warnings: list[str]


def export_workspace(
    knowledge_base: KnowledgeBase,
    conversations: ConversationStore | None,
    scope: AccessContext,
) -> bytes:
    """Zip the documents the caller can access, their index and the caller's conversations."""
    snapshot = knowledge_base.snapshot()
    documents = [
        document
        for document in snapshot.documents.values()
        if document.workspace_id == scope.workspace_id
        and scope.permits(document.workspace_id, document.owner_id, document.required_roles)
    ]
    sources = {document.source for document in documents}
    positions = [
        position
        for position, chunk in enumerate(snapshot.chunks)
        if chunk.workspace_id == scope.workspace_id and chunk.source in sources
    ]
    manifest = Manifest(
        format_version=FORMAT_VERSION,
        dimension=int(snapshot.vectors.shape[1]) if positions else 0,
        documents=documents,
        chunks=[snapshot.chunks[position] for position in positions],
        conversations=conversations.export_all(scope) if conversations is not None else [],
    )
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(MANIFEST, manifest.model_dump_json())
        vectors = snapshot.vectors[positions] if positions else np.empty(0)
        archive.writestr(VECTORS, np.asarray(vectors, dtype="<f4").tobytes())
        for digest, source in {(d.source_sha256, d.source) for d in documents}:
            path = knowledge_base.raw_path(source, digest)
            archive.writestr(f"raw/{path.name}", path.read_bytes())
    return output.getvalue()


def _read_backup(
    knowledge_base: KnowledgeBase, content: bytes
) -> tuple[Manifest, np.ndarray, dict[str, bytes]]:
    """Parse and verify a backup completely before anything is written."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            if sum(entry.file_size for entry in archive.infolist()) > MAX_UNPACKED_BYTES:
                raise ValueError("The backup is too large when unpacked.")
            manifest = Manifest.model_validate(json.loads(archive.read(MANIFEST)))
            if manifest.format_version != FORMAT_VERSION:
                raise ValueError("This backup was made by an incompatible version.")
            vectors = np.frombuffer(archive.read(VECTORS), dtype="<f4").astype(np.float32)
            raw: dict[str, bytes] = {}
            for document in manifest.documents:
                if not document.source or "\x00" in document.source:
                    raise ValueError("The backup has an invalid document name.")
                name = knowledge_base.raw_path(document.source, document.source_sha256).name
                data = archive.read(f"raw/{name}")
                if hashlib.sha256(data).hexdigest() != document.source_sha256:
                    raise ValueError("A source file does not match its checksum.")
                raw[document.source] = data
    except (zipfile.BadZipFile, KeyError, json.JSONDecodeError, ValidationError) as error:
        raise ValueError("The file is not a valid workspace backup.") from error

    if len(raw) != len(manifest.documents):
        raise ValueError("The backup lists a document more than once.")
    if len(vectors) != len(manifest.chunks) * manifest.dimension or (
        manifest.chunks and not manifest.dimension
    ):
        raise ValueError("The backup's chunks and embeddings do not match.")
    if not np.isfinite(vectors).all():
        raise ValueError("The backup contains invalid embeddings.")
    digests = {document.source: document.source_sha256 for document in manifest.documents}
    if any(digests.get(chunk.source) != chunk.source_sha256 for chunk in manifest.chunks):
        raise ValueError("The backup contains a chunk without a matching document.")
    shape = (len(manifest.chunks), manifest.dimension)
    return manifest, vectors.reshape(shape), raw


def import_workspace(
    knowledge_base: KnowledgeBase,
    conversations: ConversationStore | None,
    scope: AccessContext,
    content: bytes,
) -> RestoreResult:
    """Restore a backup into the caller's workspace, replacing documents with the same name."""
    manifest, vectors, raw = _read_backup(knowledge_base, content)
    knowledge_base.restore(scope, manifest.documents, manifest.chunks, vectors, raw)
    restored = 0
    warnings = [KEY_WARNING]
    if conversations is not None:
        restored = conversations.restore(scope, manifest.conversations)
    elif manifest.conversations:
        warnings.append("Conversations were skipped: no database is configured.")
    return RestoreResult(
        documents=len(manifest.documents),
        chunks=len(manifest.chunks),
        conversations=restored,
        warnings=warnings,
    )
