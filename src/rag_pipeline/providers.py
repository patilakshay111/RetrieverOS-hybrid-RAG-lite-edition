# providers.py: lite model-provider presets, selection persistence, and client wiring.
#
# Single-user deployments talk to several OpenAI-compatible backends (OpenAI,
# OpenCode Go, Gemini) plus Anthropic for chat. The dashboard picks a provider
# per purpose (chat answers vs embeddings); this module resolves the effective
# endpoint + model and builds the right LangChain client.
#
# Selection lives in DATA_DIR/provider.json (no migration needed). API keys stay
# encrypted in UserCredentialStore under "<workspace_id>:chat" / ":embeddings"
# rows, with the legacy bare-workspace row as fallback.

from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from pathlib import Path

from rag_pipeline.config import Settings

STORE_FILENAME = "provider.json"

CHAT_PROVIDERS = ("openai", "opencode", "gemini", "anthropic")
EMBEDDING_PROVIDERS = ("openai", "opencode", "gemini")

PRESETS: dict[str, dict[str, object]] = {
    "openai": {
        "label": "OpenAI",
        "key_hint": "sk-... (platform.openai.com → API keys)",
        "key_url": "https://platform.openai.com/api-keys",
        "chat_base_url": None,
        "default_chat_model": "gpt-4o-mini",
        "embedding_base_url": None,
        "default_embedding_model": "text-embedding-3-small",
    },
    "opencode": {
        "label": "OpenCode Go",
        "key_hint": "oc_sk-... (Console → Account → Personal API keys)",
        "key_url": "https://opencode.ai/console",
        "chat_base_url": "https://opencode.ai/inference/go/openai/v1",
        "default_chat_model": "deepseek-v4.1-flash",
        "embedding_base_url": "https://opencode.ai/inference/go/openai/v1",
        "default_embedding_model": "text-embedding-3-small",
    },
    "gemini": {
        "label": "Google Gemini",
        "key_hint": "AIza... (aistudio.google.com/apikey, free tier)",
        "key_url": "https://aistudio.google.com/apikey",
        "chat_base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "default_chat_model": "gemini-2.0-flash",
        "embedding_base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "default_embedding_model": "text-embedding-004",
    },
    "anthropic": {
        "label": "Anthropic Claude",
        "key_hint": "sk-ant-... (console.anthropic.com → API keys)",
        "key_url": "https://console.anthropic.com/",
        "chat_base_url": None,
        "default_chat_model": "claude-haiku-4-5",
        "embedding_base_url": None,
        "default_embedding_model": "text-embedding-3-small",
    },
}


# Embedding endpoints this client shape is verified against. Other model IDs
# fail at the provider (e.g. Go's qwen3-embedding-8b expects a different
# request shape), so the settings API rejects them with a clear 422 instead
# of a broken ingest at upload time.
ALLOWED_EMBEDDING_MODELS = {
    "openai": frozenset(
        {"text-embedding-3-small", "text-embedding-3-large", "text-embedding-ada-002"}
    ),
    "opencode": frozenset({"text-embedding-3-small"}),
    "gemini": frozenset({"text-embedding-004"}),
}


# Prefixes that identify a real model-provider key (usable for API calls).
# Anything else is treated as an identity-only passphrase: it still isolates
# a private space, but model calls require saved keys from API Key settings.
PROVIDER_KEY_PREFIXES = ("oc_sk_", "sk-ant-", "sk-", "AIza")


def looks_like_provider_key(value: str | None) -> bool:
    """Heuristic: does this text look like a real provider key?"""
    if not value:
        return False
    text = value.strip()
    return len(text) >= 8 and text.startswith(PROVIDER_KEY_PREFIXES)


def _validate_embedding_model(provider: str, model: str, base_url: str | None) -> None:
    preset = PRESETS.get(provider, {})
    if base_url and base_url != preset.get("embedding_base_url"):
        return  # Custom endpoint: caller's responsibility.
    allowed = ALLOWED_EMBEDDING_MODELS.get(provider, frozenset())
    if allowed and model not in allowed:
        raise ValueError(
            f"Embedding model {model!r} is not supported on {provider} "
            f"through this client; use one of: {', '.join(sorted(allowed))}."
        )


@dataclass(frozen=True)
class PurposeConfig:
    provider: str
    model: str
    base_url: str | None
    has_key: bool = False


@dataclass(frozen=True)
class ProviderSelection:
    chat: PurposeConfig
    embeddings: PurposeConfig


def _preset_default_purpose(settings: Settings, purpose: str) -> PurposeConfig:
    base_url = (settings.openai_base_url or "").rstrip("/") or None
    if base_url and "opencode.ai" in base_url:
        provider = "opencode"
    elif base_url and "generativelanguage.googleapis.com" in base_url:
        provider = "gemini"
    else:
        provider = "openai"
    if purpose == "chat":
        return PurposeConfig(
            provider=provider,
            model=settings.chat_model,
            base_url=base_url,
        )
    return PurposeConfig(
        provider=provider,
        model=settings.embedding_model,
        base_url=base_url,
    )


def default_selection(settings: Settings) -> ProviderSelection:
    """Selection derived from environment only (no stored override)."""
    return ProviderSelection(
        chat=_preset_default_purpose(settings, "chat"),
        embeddings=_preset_default_purpose(settings, "embeddings"),
    )


class ProviderStore:
    """Persist per-purpose provider selection as JSON under DATA_DIR."""

    def __init__(self, data_dir: Path):
        self._path = Path(data_dir) / STORE_FILENAME
        self._lock = threading.Lock()

    def _read_raw(self) -> dict:
        try:
            return json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def read(self, settings: Settings, user_id: str | None = None) -> ProviderSelection:
        raw = self._read_raw()
        if not isinstance(raw, dict):
            raw = {}
        # Legacy flat {"chat": ..., "embeddings": ...} file acts as the default.
        if "users" in raw and isinstance(raw.get("users"), dict):
            default_raw = raw.get("default", {})
            users = raw["users"]
        else:
            default_raw = raw
            users = {}
        user_raw: dict = {}
        if user_id:
            maybe = users.get(user_id)
            if isinstance(maybe, dict):
                user_raw = maybe
        default_chat = _preset_default_purpose(settings, "chat")
        default_emb = _preset_default_purpose(settings, "embeddings")
        base_chat = default_raw.get("chat", {}) if isinstance(default_raw, dict) else {}
        base_emb = default_raw.get("embeddings", {}) if isinstance(default_raw, dict) else {}
        user_chat = user_raw.get("chat", {}) if isinstance(user_raw, dict) else {}
        user_emb = user_raw.get("embeddings", {}) if isinstance(user_raw, dict) else {}
        chat_raw = {**base_chat, **user_chat}
        emb_raw = {**base_emb, **user_emb}
        chat_provider = str(chat_raw.get("provider") or default_chat.provider)
        if chat_provider not in CHAT_PROVIDERS:
            chat_provider = default_chat.provider
        emb_provider = str(emb_raw.get("provider") or default_emb.provider)
        if emb_provider not in EMBEDDING_PROVIDERS:
            emb_provider = (
                default_emb.provider
                if default_emb.provider in EMBEDDING_PROVIDERS
                else "openai"
            )
        preset_chat = PRESETS[chat_provider]
        preset_emb = PRESETS[emb_provider]
        return ProviderSelection(
            chat=PurposeConfig(
                provider=chat_provider,
                model=str(chat_raw.get("model") or preset_chat["default_chat_model"]),
                base_url=(chat_raw.get("base_url") or preset_chat["chat_base_url"] or None),
            ),
            embeddings=PurposeConfig(
                provider=emb_provider,
                model=str(emb_raw.get("model") or preset_emb["default_embedding_model"]),
                base_url=(emb_raw.get("base_url") or preset_emb["embedding_base_url"] or None),
            ),
        )

    def write(
        self,
        chat_provider: str | None = None,
        chat_model: str | None = None,
        chat_base_url: str | None = None,
        embedding_provider: str | None = None,
        embedding_model: str | None = None,
        embedding_base_url: str | None = None,
        user_id: str | None = None,
    ) -> None:
        raw = self._read_raw()
        if not isinstance(raw, dict):
            raw = {}
        if "users" in raw or user_id:
            users = raw.get("users", {})
            if not isinstance(users, dict):
                users = {}
            default = raw.get("default", {})
            if not isinstance(default, dict):
                default = {}
            if "users" not in raw and ("chat" in raw or "embeddings" in raw):
                # Migrate legacy flat file into the default section.
                default = {
                    "chat": dict(raw.get("chat", {})),
                    "embeddings": dict(raw.get("embeddings", {})),
                }
            target_parent: dict = default
            if user_id:
                target = users.get(user_id)
                if not isinstance(target, dict):
                    target = {}
                users[user_id] = target
                target_parent = target
            else:
                target_parent = default
            self._apply_update(
                target_parent,
                chat_provider,
                chat_model,
                chat_base_url,
                embedding_provider,
                embedding_model,
                embedding_base_url,
            )
            payload: dict = {"default": target_parent if user_id is None else default}
            if user_id is not None:
                payload = {"default": default, "users": users}
            elif users:
                payload["users"] = users
        else:
            payload = {"chat": dict(raw.get("chat", {})), "embeddings": dict(raw.get("embeddings", {}))}
            self._apply_update(
                payload,
                chat_provider,
                chat_model,
                chat_base_url,
                embedding_provider,
                embedding_model,
                embedding_base_url,
                flat=True,
            )
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._path.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload), encoding="utf-8")
            tmp.replace(self._path)

    @staticmethod
    def _apply_update(
        target: dict,
        chat_provider: str | None,
        chat_model: str | None,
        chat_base_url: str | None,
        embedding_provider: str | None,
        embedding_model: str | None,
        embedding_base_url: str | None,
        flat: bool = False,
    ) -> None:
        chat = target.setdefault("chat", {})
        emb = target.setdefault("embeddings", {})
        if chat_provider is not None:
            if chat_provider not in CHAT_PROVIDERS:
                raise ValueError(f"Unknown chat provider: {chat_provider}")
            chat["provider"] = chat_provider
        if chat_model is not None:
            if not chat_model.strip() or len(chat_model) > 128:
                raise ValueError("Chat model must be 1-128 characters.")
            chat["model"] = chat_model.strip()
        if chat_base_url is not None:
            chat["base_url"] = chat_base_url.strip() or None
        if embedding_provider is not None:
            if embedding_provider not in EMBEDDING_PROVIDERS:
                raise ValueError(f"Unknown embedding provider: {embedding_provider}")
            emb["provider"] = embedding_provider
        if embedding_model is not None:
            if not embedding_model.strip() or len(embedding_model) > 128:
                raise ValueError("Embedding model must be 1-128 characters.")
            emb["model"] = embedding_model.strip()
        if embedding_base_url is not None:
            emb["base_url"] = embedding_base_url.strip() or None
        # Reject embedding models this client cannot drive. Resolve the
        # effective provider/model/URL after this update (preset defaults
        # fill in anything unset).
        if (
            embedding_provider is not None
            or embedding_model is not None
            or embedding_base_url is not None
        ):
            effective_provider = str(emb.get("provider") or "openai")
            if effective_provider not in EMBEDDING_PROVIDERS:
                effective_provider = "openai"
            preset = PRESETS[effective_provider]
            effective_model = str(
                emb.get("model") or preset["default_embedding_model"]
            )
            effective_base = emb.get("base_url")
            if effective_base is None:
                effective_base = preset["embedding_base_url"]
            _validate_embedding_model(
                effective_provider, effective_model, effective_base
            )


# --- encrypted key slots (per-purpose rows, legacy bare row as fallback) ---

_CHAT_SUFFIX = ":chat"
_EMBEDDINGS_SUFFIX = ":embeddings"


def get_purpose_key(store, user_id: str, workspace_id: str, purpose: str) -> str | None:
    suffix = _CHAT_SUFFIX if purpose == "chat" else _EMBEDDINGS_SUFFIX
    key = store.get_key(user_id, f"{workspace_id}{suffix}")
    if key is not None:
        return key
    return store.get_key(user_id, workspace_id)


def set_purpose_key(store, user_id: str, workspace_id: str, purpose: str, api_key: str) -> None:
    suffix = _CHAT_SUFFIX if purpose == "chat" else _EMBEDDINGS_SUFFIX
    store.set_key(user_id, f"{workspace_id}{suffix}", api_key)
    # Backfill the legacy row so older single-key clients keep working.
    if store.get_key(user_id, workspace_id) is None:
        store.set_key(user_id, workspace_id, api_key)


def delete_purpose_key(store, user_id: str, workspace_id: str, purpose: str) -> None:
    suffix = _CHAT_SUFFIX if purpose == "chat" else _EMBEDDINGS_SUFFIX
    store.delete_key(user_id, f"{workspace_id}{suffix}")


def has_purpose_key(store, user_id: str, workspace_id: str, purpose: str) -> bool:
    suffix = _CHAT_SUFFIX if purpose == "chat" else _EMBEDDINGS_SUFFIX
    return store.has_key(user_id, f"{workspace_id}{suffix}") or store.has_key(
        user_id, workspace_id
    )
