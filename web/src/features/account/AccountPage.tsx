import { useEffect, useState, type FormEvent } from "react";
import type { WorkspaceRequest } from "../../api/types";

function messageFor(error: unknown): string {
  return error instanceof Error ? error.message : "The request failed. Retry when ready.";
}

interface ProviderInfo {
  label: string;
  key_hint: string;
  key_url: string;
  default_chat_model: string;
  default_embedding_model: string;
  default_chat_base_url: string | null;
  default_embedding_base_url: string | null;
  supports_chat: boolean;
  supports_embeddings: boolean;
}

interface PurposeState {
  provider: string;
  model: string;
  base_url: string | null;
  has_key: boolean;
}

interface LlmSettings {
  chat: PurposeState;
  embeddings: PurposeState;
  providers: Record<string, ProviderInfo>;
}

export default function AccountPage({ request }: { request: WorkspaceRequest }) {
  const [settings, setSettings] = useState<LlmSettings | null>(null);
  const [chatKey, setChatKey] = useState("");
  const [embKey, setEmbKey] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    request<LlmSettings>("/v1/settings/llm")
      .then((result) => {
        if (active) setSettings(result);
      })
      .catch((loadError: unknown) => {
        if (active) setError(messageFor(loadError));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [request]);

  function update(purpose: "chat" | "embeddings", patch: Partial<PurposeState>) {
    setSettings((current) =>
      current ? { ...current, [purpose]: { ...current[purpose], ...patch } } : current,
    );
    setSuccess(null);
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!settings) return;
    setSaving(true);
    setError(null);
    setSuccess(null);
    try {
      await request<{ updated: boolean }>("/v1/settings/llm", {
        method: "PUT",
        body: JSON.stringify({
          chat_provider: settings.chat.provider,
          chat_model: settings.chat.model,
          chat_base_url:
            settings.chat.base_url ?? settings.providers[settings.chat.provider]?.default_chat_base_url ?? null,
          chat_key: chatKey.trim() || undefined,
          embedding_provider: settings.embeddings.provider,
          embedding_model: settings.embeddings.model,
          embedding_base_url:
            settings.embeddings.base_url ??
            settings.providers[settings.embeddings.provider]?.default_embedding_base_url ??
            null,
          embedding_key: embKey.trim() || undefined,
        }),
      });
      setChatKey("");
      setEmbKey("");
      const refreshed = await request<LlmSettings>("/v1/settings/llm");
      setSettings(refreshed);
      setSuccess("Provider settings saved. New questions use them immediately.");
    } catch (saveError) {
      setError(messageFor(saveError));
    } finally {
      setSaving(false);
    }
  }

  if (loading || !settings) {
    return (
      <section className="page-section narrow-section" aria-labelledby="account-title">
        <div className="page-heading">
          <div>
            <p className="eyebrow">Model providers</p>
            <h1 id="account-title">API Key</h1>
          </div>
        </div>
        {error ? (
          <p className="notice notice-error" role="alert">{error}</p>
        ) : (
          <p className="muted-copy">Loading provider settings…</p>
        )}
      </section>
    );
  }

  const chatInfo = settings.providers[settings.chat.provider];
  const embInfo = settings.providers[settings.embeddings.provider];

  return (
    <section className="page-section narrow-section" aria-labelledby="account-title">
      <div className="page-heading">
        <div>
          <p className="eyebrow">Model providers</p>
          <h1 id="account-title">API <span className="grad-text-rainbow">Key</span></h1>
          <p className="muted-copy">
            Pick which backend answers and which one embeds. Keys are encrypted on the
            server and scoped to your personal key identity.
          </p>
        </div>
      </div>

      {error && <p className="notice notice-error" role="alert">{error}</p>}
      {success && <output className="notice notice-success">{success}</output>}

      <form onSubmit={(event) => void save(event)}>
        <section className="form-card" aria-labelledby="chat-title">
          <div className="section-heading">
            <div>
              <h2 id="chat-title">Talking model <span aria-hidden="true">💬</span></h2>
              <p className="muted-copy">Answers, citation checks, and completeness judging.</p>
            </div>
            {settings.chat.has_key && <span className="status-pill">Key saved</span>}
          </div>
          <label>
            Provider
            <select
              value={settings.chat.provider}
              onChange={(event) => update("chat", { provider: event.target.value })}
            >
              {Object.entries(settings.providers)
                .filter(([, info]) => info.supports_chat)
                .map(([id, info]) => (
                  <option key={id} value={id}>{info.label}</option>
                ))}
            </select>
          </label>
          <label>
            Model
            <input
              value={settings.chat.model}
              onChange={(event) => update("chat", { model: event.target.value })}
              maxLength={128}
              placeholder={chatInfo?.default_chat_model ?? ""}
            />
          </label>
          <label>
            Chat API key
            <input
              type="password"
              autoComplete="new-password"
              value={chatKey}
              onChange={(event) => setChatKey(event.target.value)}
              minLength={8}
              maxLength={512}
              placeholder={settings.chat.has_key ? "Saved — paste to replace" : chatInfo?.key_hint ?? ""}
            />
          </label>
          {chatInfo && (
            <p className="field-help">
              Get a key: <a href={chatInfo.key_url} target="_blank" rel="noreferrer">{chatInfo.key_url}</a>
              <br />Endpoint: <span className="font-mono">{settings.chat.base_url ?? chatInfo.default_chat_base_url ?? "provider default"}</span>
            </p>
          )}
        </section>

        <section className="form-card" aria-labelledby="emb-title">
          <div className="section-heading">
            <div>
              <h2 id="emb-title">Embedding model <span aria-hidden="true">🧭</span></h2>
              <p className="muted-copy">Turns uploads and questions into vectors for retrieval.</p>
            </div>
            {settings.embeddings.has_key && <span className="status-pill">Key saved</span>}
          </div>
          <label>
            Provider
            <select
              value={settings.embeddings.provider}
              onChange={(event) => update("embeddings", { provider: event.target.value })}
            >
              {Object.entries(settings.providers)
                .filter(([, info]) => info.supports_embeddings)
                .map(([id, info]) => (
                  <option key={id} value={id}>{info.label}</option>
                ))}
            </select>
          </label>
          <label>
            Model
            <input
              value={settings.embeddings.model}
              onChange={(event) => update("embeddings", { model: event.target.value })}
              maxLength={128}
              placeholder={embInfo?.default_embedding_model ?? ""}
            />
          </label>
          <label>
            Embedding API key
            <input
              type="password"
              autoComplete="new-password"
              value={embKey}
              onChange={(event) => setEmbKey(event.target.value)}
              minLength={8}
              maxLength={512}
              placeholder={settings.embeddings.has_key ? "Saved — paste to replace" : embInfo?.key_hint ?? ""}
            />
          </label>
          {embInfo && (
            <p className="field-help">
              Usually the same key as chat. Endpoint:{" "}
              <span className="font-mono">{settings.embeddings.base_url ?? embInfo.default_embedding_base_url ?? "provider default"}</span>
            </p>
          )}
        </section>

        <div className="form-actions">
          <button className="button button-primary" type="submit" disabled={saving}>
            {saving ? "Saving…" : "Save providers"}
          </button>
        </div>
      </form>
    </section>
  );
}
