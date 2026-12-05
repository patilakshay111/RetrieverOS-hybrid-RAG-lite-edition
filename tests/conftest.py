import os

import pytest


os.environ["DATABASE_URL"] = "sqlite:///./.pytest-runtime.db"
os.environ["SMTP_HOST"] = ""

# The lite .env enables single-user conveniences (LITE_MODE, forced personal
# keys, custom model endpoint, relaxed retrieval gate, non-default ports)
# that would otherwise leak into the enterprise-behavior suite via load_dotenv.
# Scrub every app-controlled variable so tests see code defaults unless they
# set the variables explicitly.
_SCRUBBED_ENV_VARS = (
    "APP_ENV",
    "OPENAI_API_KEY",
    "OPENAI_BASE_URL",
    "OPENAI_CHAT_MODEL",
    "OPENAI_EMBEDDING_MODEL",
    "OPENCODE_SESSION_ID",
    "API_KEY",
    "OIDC_ISSUER_URL",
    "OIDC_JWKS_URL",
    "OIDC_AUDIENCE",
    "GOOGLE_OAUTH_CLIENT_ID",
    "GOOGLE_OAUTH_CLIENT_SECRET",
    "QDRANT_URL",
    "QDRANT_VECTOR_SIZE",
    "REDIS_URL",
    "REDIS_CACHE_TTL_SECONDS",
    "REDIS_CACHE_MAX_VALUE_BYTES",
    "REDIS_RATE_LIMIT_REQUESTS",
    "REDIS_RATE_LIMIT_WINDOW_SECONDS",
    "USER_KEY_ENCRYPTION_KEY",
    "DATA_DIR",
    "CHUNK_SIZE",
    "CHUNK_OVERLAP",
    "SEMANTIC_SIMILARITY_THRESHOLD",
    "DEDUPLICATION_THRESHOLD",
    "DENSE_WEIGHT",
    "SPARSE_WEIGHT",
    "RRF_K",
    "DENSE_TOP_K",
    "SPARSE_TOP_K",
    "RERANK_TOP_K",
    "FINAL_TOP_K",
    "RERANKER_ENABLED",
    "RERANKER_MODEL",
    "MIN_RETRIEVAL_CONFIDENCE",
    "RETRIEVAL_DENSE_FLOOR",
    "RETRIEVAL_DENSE_RANGE",
    "MAX_UPLOAD_BYTES",
    "CORS_ORIGINS",
    "WEB_BASE_URL",
    "INVITATION_EXPIRY_HOURS",
    "SMTP_PORT",
    "SMTP_USERNAME",
    "SMTP_PASSWORD",
    "SMTP_USE_STARTTLS",
    "SMTP_FROM",
    "LITE_MODE",
    "LITE_REQUIRE_KEY",
)


@pytest.fixture(autouse=True)
def _neutral_lite_env(monkeypatch):
    for name in _SCRUBBED_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./.pytest-runtime.db")
    # Keep the DATABASE_URL/USER_KEY_ENCRYPTION_KEY pair consistent.
    monkeypatch.setenv(
        "USER_KEY_ENCRYPTION_KEY", "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA="
    )
    monkeypatch.setenv("SMTP_HOST", "")
