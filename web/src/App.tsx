import { useEffect, useLayoutEffect, useState, type FormEvent } from "react";
import type { OidcClient } from "./auth/AuthProvider";
import { AuthProvider, useAuth } from "./auth/AuthProvider";
import { authConfig } from "./auth/authConfig";
import AppShell from "./layout/AppShell";
import {
  WorkspaceProvider,
  useWorkspace,
  type Workspace,
} from "./workspaces/WorkspaceProvider";

const INVITATION_STORAGE_KEY = "retrieveros.invitation-token";

function readInvitationToken(): string | null {
  const isInvitationPath = window.location.pathname === "/invite";
  const queryToken = isInvitationPath
    ? new URLSearchParams(window.location.search).get("token")
    : null;
  const fragmentToken = isInvitationPath
    ? new URLSearchParams(window.location.hash.slice(1)).get("token")
    : null;
  return queryToken ?? fragmentToken ?? sessionStorage.getItem(INVITATION_STORAGE_KEY);
}

function removeInvitationTokenFromUrl() {
  const url = new URL(window.location.href);
  url.searchParams.delete("token");
  const fragment = new URLSearchParams(url.hash.slice(1));
  fragment.delete("token");
  url.hash = fragment.toString();
  window.history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`);
}

function KeyGate() {
  const { loginWithApiKey, error } = useAuth();
  const [key, setKey] = useState("");
  const [saving, setSaving] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setLocalError(null);
    try {
      await loginWithApiKey(key);
    } catch (gateError) {
      setLocalError(gateError instanceof Error ? gateError.message : "That key was not accepted.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="landing-layout">
      <section className="landing-intro">
        <a className="brand" href="/" aria-label="RetrieverOS home">
          <img className="brand-logo-mark" src="/logo-icon.png" alt="RetrieverOS" />
        </a>
        <div className="landing-copy">
          <p className="eyebrow">Private knowledge, grounded answers</p>
          <h1>Your documents.<br />Your key. <span className="grad-text-rainbow">Your space.</span></h1>
          <p className="landing-lede">
            Everyone uses their own provider key — your documents, conversations, and
            settings stay in a workspace only that key can open.
          </p>
          <section className="feature-list" aria-label="Supported keys">
            <div className="feature-item">
              <span className="feature-number">OC</span>
              <div><strong>OpenCode Go</strong><span>oc_sk-… key · cheapest, recommended</span></div>
            </div>
            <div className="feature-item">
              <span className="feature-number">AI</span>
              <div><strong>OpenAI</strong><span>sk-… key · gpt-4o-mini + embeddings</span></div>
            </div>
          </section>
        </div>
        <p className="landing-footnote">Your key never leaves this browser except to call the model provider.</p>
      </section>

      <section className="sign-in-panel" aria-labelledby="key-gate-title">
        <div className="sign-in-card">
          <p className="eyebrow">Private access</p>
          <h2 id="key-gate-title">Enter your provider key</h2>
          <p className="muted-copy">
            Paste the key you want to bill usage to. A private workspace is created for it automatically.
          </p>
          <ul className="key-instructions">
            <li><strong>Fastest start:</strong> use your real provider key (<span className="font-mono">oc_sk-…</span> or <span className="font-mono">sk-…</span>) — it signs you in <em>and</em> pays for answers.</li>
            <li><strong>No key handy?</strong> Any memorable passphrase (8+ characters) opens your private space — then add a real provider key under <strong>API Key</strong> before asking.</li>
            <li><strong>Keep it secret:</strong> anyone holding your sign-in text can open your space, like a password. Your sign-in is never stored anywhere — only an irreversible hash identifies your space.</li>
            <li><strong>Real API keys</strong> saved under API Key are encrypted before storage and are never shown again.</li>
          </ul>
          {(localError || error) && (
            <p className="notice notice-error" role="alert">{localError ?? error}</p>
          )}
          <form onSubmit={(event) => void submit(event)}>
            <label>
              Provider API key
              <input
                type="password"
                autoComplete="off"
                value={key}
                onChange={(event) => setKey(event.target.value)}
                minLength={8}
                maxLength={512}
                placeholder="oc_sk-… or sk-…"
              />
            </label>
            <div className="sign-in-actions">
              <button className="button button-primary sign-in-button" type="submit" disabled={saving || key.trim().length < 8}>
                {saving ? "Opening your space…" : "Open my space"}
              </button>
            </div>
          </form>
          <p className="sign-in-note">
            Stored only in this browser. Switch keys to switch spaces.
          </p>
        </div>
      </section>

      <footer className="app-footer landing-footer">
        <span>
          Built by <a href="https://github.com/patilakshay111" target="_blank" rel="noreferrer">Akshay Patil</a>
        </span>
        <span aria-hidden="true">·</span>
        <a href="https://github.com/patilakshay111/retrieveros-lite" target="_blank" rel="noreferrer">GitHub repo</a>
      </footer>
    </main>
  );
}

function LandingPage() {
  const { login, error } = useAuth();

  return (
    <main className="landing-layout">
      <section className="landing-intro">
        <a className="brand" href="/" aria-label="RetrieverOS home">
          <picture>
            <source media="(prefers-color-scheme: light)" srcSet="/logo-light.png" />
            <img className="brand-logo" src="/logo-dark.png" alt="RetrieverOS" />
          </picture>
        </a>
        <div className="landing-copy">
          <p className="eyebrow">Private knowledge, grounded answers</p>
          <h1>Your documents.<br />Your workspace.</h1>
          <p className="landing-lede">
            Search trusted workspace documents with answers linked to their source evidence.
          </p>
          <section className="feature-list" aria-label="Workspace features">
            <div className="feature-item">
              <span className="feature-number">01</span>
              <div><strong>Isolated by workspace</strong><span>Membership and document access are checked by the API.</span></div>
            </div>
            <div className="feature-item">
              <span className="feature-number">02</span>
              <div><strong>Evidence with every answer</strong><span>Inspect retrieved passages and citation checks.</span></div>
            </div>
            <div className="feature-item">
              <span className="feature-number">03</span>
              <div><strong>Your model key</strong><span>Store a private key encrypted by the application API.</span></div>
            </div>
          </section>
        </div>
        <p className="landing-footnote">Secure access powered by your organization identity provider.</p>
      </section>

      <section className="sign-in-panel" aria-labelledby="sign-in-title">
        <div className="sign-in-card">
          <p className="eyebrow">Welcome back</p>
          <h2 id="sign-in-title">Sign in to your workspace</h2>
          <p className="muted-copy">
            Continue using your organization account. Join an invitation or create a named workspace to get started.
          </p>
          {error && <p className="notice notice-error" role="alert">{error}</p>}
          <button
            type="button"
            className="button button-primary sign-in-button"
            onClick={() => void login().catch(() => undefined)}
          >
            Continue with organization account
          </button>
          <p className="sign-in-note">
            Your session is managed by the identity provider. Access tokens stay in memory.
          </p>
        </div>
      </section>

      <footer className="app-footer landing-footer">
        <span>
          Built by <a href="https://github.com/patilakshay111" target="_blank" rel="noreferrer">Akshay Patil</a>
        </span>
        <span aria-hidden="true">·</span>
        <a href="https://github.com/patilakshay111/retrieveros-lite" target="_blank" rel="noreferrer">GitHub repo</a>
      </footer>
    </main>
  );
}

function WorkspaceContent({
  onSignOut,
  invitationToken,
  clearInvitationToken,
}: {
  onSignOut(): void;
  invitationToken: string | null;
  clearInvitationToken(): void;
}) {
  const auth = useAuth();
  const { workspaces, loading, error, refresh } = useWorkspace();
  const [inviteState, setInviteState] = useState<"idle" | "pending" | "accepted" | "error">("idle");
  const [inviteError, setInviteError] = useState<string | null>(null);
  const [workspaceName, setWorkspaceName] = useState("");
  const [workspaceDescription, setWorkspaceDescription] = useState("");
  const [workspaceCreateError, setWorkspaceCreateError] = useState<string | null>(null);
  const [creatingWorkspace, setCreatingWorkspace] = useState(false);
  const noAuth = authConfig.mode === "none";
  useEffect(() => {
    if (!noAuth) return;
    if (loading || workspaces.length > 0 || creatingWorkspace) return;
    // NO-AUTH clean RAG: ensure exactly one default workspace, no manual setup.
    setCreatingWorkspace(true);
    auth
      .request<Workspace>("/v1/workspaces", {
        method: "POST",
        body: JSON.stringify({ name: "My Documents", description: "Default local workspace" }),
      })
      .then((created) => refresh(created.id))
      .catch((e: unknown) => {
        setWorkspaceCreateError(e instanceof Error ? e.message : "Unable to create workspace.");
      })
      .finally(() => setCreatingWorkspace(false));
  }, [noAuth, loading, workspaces.length, creatingWorkspace, auth, refresh]);
  useEffect(() => {
    if (noAuth) return; // invites disabled in no-auth mode
    if (!invitationToken || inviteState !== "idle") return;
    setInviteState("pending");
    auth
      .request<{ workspace_id: string }>("/v1/invitations/accept", {
        method: "POST",
        body: JSON.stringify({ token: invitationToken }),
      })
      .then(async (acceptedInvitation) => {
        clearInvitationToken();
        window.history.replaceState(null, "", "/");
        setInviteState("accepted");
        try {
          await refresh(acceptedInvitation.workspace_id);
        } catch {
          setInviteError("Invitation accepted. Reload the page to refresh workspace access.");
        }
      })
      .catch((acceptError: unknown) => {
        setInviteError(acceptError instanceof Error ? acceptError.message : "Unable to accept invitation.");
        setInviteState("error");
      });
  }, [auth, clearInvitationToken, invitationToken, inviteState, refresh, noAuth]);

  async function createWorkspace(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setWorkspaceCreateError(null);
    setCreatingWorkspace(true);
    let workspaceCreated = false;
    try {
      const created = await auth.request<Workspace>("/v1/workspaces", {
        method: "POST",
        body: JSON.stringify({
          name: workspaceName,
          description: workspaceDescription,
        }),
      });
      workspaceCreated = true;
      await refresh(created.id);
    } catch (creationError: unknown) {
      setWorkspaceCreateError(
        workspaceCreated
          ? "Workspace created, but access could not be refreshed. Reload the page to continue."
          : creationError instanceof Error
            ? creationError.message
            : "Unable to create the workspace.",
      );
    } finally {
      setCreatingWorkspace(false);
    }
  }

  if (invitationToken || inviteState !== "idle") {
    return (
      <main className="loading-view">
        {inviteState === "pending" && <output>Accepting your workspace invitation…</output>}
        {inviteState === "accepted" && <output>Invitation accepted. Your workspace access is ready.</output>}
        {inviteState === "error" && <p className="notice notice-error" role="alert">{inviteError}</p>}
        {inviteState === "accepted" && (
          <button type="button" className="button button-primary" onClick={() => setInviteState("idle")}>
            Continue to workspace
          </button>
        )}
      </main>
    );
  }

  if (loading) {
    return <main className="loading-view" aria-busy="true"><p>Loading your workspace…</p></main>;
  }

  if (error) {
    return (
      <main className="loading-view">
        <h1>Workspace could not be loaded</h1>
        <p className="notice notice-error" role="alert">{error}</p>
        <button type="button" className="button button-primary" onClick={() => void refresh().catch(() => undefined)}>
          Retry
        </button>
      </main>
    );
  }

  if (workspaces.length === 0) {
    return (
      <main className="loading-view">
        <section className="sign-in-card workspace-creation-card">
          <p className="eyebrow">First-time setup</p>
          <h1>Create a workspace</h1>
          <p className="muted-copy">
            Give your team a private place to organize documents and grounded answers.
          </p>
          {workspaceCreateError && (
            <p className="notice notice-error" role="alert">{workspaceCreateError}</p>
          )}
          <form onSubmit={(event) => void createWorkspace(event)}>
            <label>
              Workspace name
              <input
                autoComplete="organization"
                maxLength={255}
                minLength={1}
                name="workspaceName"
                onChange={(event) => setWorkspaceName(event.target.value)}
                required
                value={workspaceName}
              />
            </label>
            <label>
              Description
              <textarea
                maxLength={2000}
                name="workspaceDescription"
                onChange={(event) => setWorkspaceDescription(event.target.value)}
                rows={4}
                value={workspaceDescription}
              />
            </label>
            <button
              type="submit"
              className="button button-primary"
              disabled={creatingWorkspace}
            >
              {creatingWorkspace ? "Creating workspace…" : "Create workspace"}
            </button>
          </form>
        </section>
      </main>
    );
  }

  return auth.user ? <AppShell key={auth.user.id} user={auth.user} onSignOut={onSignOut} /> : null;
}

function Application({
  invitationToken,
  clearInvitationToken,
}: {
  invitationToken: string | null;
  clearInvitationToken(): void;
}) {
  const auth = useAuth();
  if (auth.status === "loading") {
    return <main className="loading-view" aria-busy="true"><p>Checking your sign-in…</p></main>;
  }
  if (auth.status === "error") {
    return (
      <main className="loading-view">
        <h1>Secure sign-in is unavailable</h1>
        <p className="notice notice-error" role="alert">{auth.error}</p>
        <button type="button" className="button button-primary" onClick={() => void auth.login().catch(() => undefined)}>
          Try sign-in again
        </button>
      </main>
    );
  }
  if (auth.status === "unauthenticated" || !auth.user) {
    if (authConfig.mode === "none") return <KeyGate />;
    return <LandingPage />;
  }

  return (
    <WorkspaceProvider key={auth.user.id} request={auth.request}>
      <WorkspaceContent
        onSignOut={() => void auth.logout().catch(() => undefined)}
        invitationToken={invitationToken}
        clearInvitationToken={clearInvitationToken}
      />
    </WorkspaceProvider>
  );
}

export default function App({ client }: { client?: OidcClient }) {
  const [invitationToken, setInvitationToken] = useState(readInvitationToken);

  useLayoutEffect(() => {
    if (!invitationToken) return;
    sessionStorage.setItem(INVITATION_STORAGE_KEY, invitationToken);
    removeInvitationTokenFromUrl();
  }, [invitationToken]);

  function clearInvitationToken() {
    sessionStorage.removeItem(INVITATION_STORAGE_KEY);
    setInvitationToken(null);
  }

  return (
    <AuthProvider client={client}>
      <Application
        invitationToken={invitationToken}
        clearInvitationToken={clearInvitationToken}
      />
    </AuthProvider>
  );
}
