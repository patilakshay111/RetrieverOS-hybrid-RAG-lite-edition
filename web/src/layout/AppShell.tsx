import { useState, type FormEvent } from "react";
import type { AuthUser } from "../auth/AuthProvider";
import { authConfig } from "../auth/authConfig";
import type { Workspace } from "../api/types";
import AccountPage from "../features/account/AccountPage";
import ChatPage from "../features/chat/ChatPage";
import DocumentsPage from "../features/documents/DocumentsPage";
import HelpPage from "../features/help/HelpPage";
import OperationsPage from "../features/operations/OperationsPage";
import WorkspaceAdminPage from "../features/workspace-admin/WorkspaceAdminPage";
import { useWorkspace } from "../workspaces/WorkspaceProvider";

type Page = "chat" | "documents" | "workspace" | "account" | "operations" | "help";

// NO-AUTH clean RAG: Chat + Documents + API key settings + Help. Workspace/Account/Operations hidden.
const navigation: { id: Page; label: string }[] = authConfig.mode === "none"
  ? [
      { id: "chat", label: "Chat" },
      { id: "documents", label: "Documents" },
      { id: "account", label: "API Key" },
      { id: "help", label: "Help" },
    ]
  : [
      { id: "chat", label: "Chat" },
      { id: "documents", label: "Documents" },
      { id: "workspace", label: "Workspace" },
      { id: "account", label: "Account" },
      { id: "operations", label: "Operations" },
    ];

export default function AppShell({
  user,
  onSignOut,
}: {
  user: AuthUser;
  onSignOut(): void;
}) {
  const { workspaces, workspace, loading, error, selectWorkspace, refresh, request } = useWorkspace();
  const [page, setPage] = useState<Page>("chat");
  const [showWorkspaceForm, setShowWorkspaceForm] = useState(false);
  const [creatingWorkspace, setCreatingWorkspace] = useState(false);
  const [workspaceName, setWorkspaceName] = useState("");
  const [workspaceDescription, setWorkspaceDescription] = useState("");
  const [workspaceCreateError, setWorkspaceCreateError] = useState<string | null>(null);
  const canAdminister =
    user.platformAdmin || Boolean(workspace?.roles.includes("admin"));
  const activePage =
    (!canAdminister && page === "workspace") || (!user.platformAdmin && page === "operations")
      ? "chat"
      : page;

  async function createWorkspace(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setWorkspaceCreateError(null);
    setCreatingWorkspace(true);
    let workspaceCreated = false;
    try {
      const created = await request<Workspace>("/v1/workspaces", {
        method: "POST",
        body: JSON.stringify({
          name: workspaceName,
          description: workspaceDescription,
        }),
      });
      workspaceCreated = true;
      await refresh(created.id);
      setWorkspaceName("");
      setWorkspaceDescription("");
      setShowWorkspaceForm(false);
    } catch (createError) {
      setWorkspaceCreateError(
        workspaceCreated
          ? "Workspace created, but access could not be refreshed. Reload the page to continue."
          : createError instanceof Error
            ? createError.message
            : "Unable to create the workspace.",
      );
    } finally {
      setCreatingWorkspace(false);
    }
  }

  if (loading) {
    return (
      <main className="loading-view" aria-busy="true">
        <p>Loading your workspace…</p>
      </main>
    );
  }

  if (!workspace) {
    return (
      <main className="loading-view">
        <h1>Workspace unavailable</h1>
        <p role="alert">{error ?? "No active workspace is available to this account."}</p>
      </main>
    );
  }

  return (
    <div className="dashboard-layout">
      <aside className="sidebar">
        <a className="brand brand-sidebar" href="/" aria-label="RetrieverOS home">
          <img className="brand-logo brand-logo-sidebar" src="/logo-light.png" alt="RetrieverOS" />
        </a>
        <a
          className="github-link"
          href="https://github.com/patilakshay111/retrieveros-lite"
          target="_blank"
          rel="noreferrer"
          aria-label="Open the retrieveros-lite GitHub repository"
        >
          <svg className="github-icon" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12" />
          </svg>
          <span>GitHub</span>
        </a>
        <p className="sidebar-label">Workspace</p>
        <label className="workspace-label">
          <span className="visually-hidden">Active workspace</span>
          <select
            aria-label="Active workspace"
            value={workspace.id}
            onChange={(event) => selectWorkspace(event.target.value)}
          >
            {workspaces.map((item) => (
              <option value={item.id} key={item.id}>
                {item.name}
                {item.document_count !== undefined ? ` (${item.document_count})` : ""}
              </option>
            ))}
          </select>
        </label>
        {authConfig.mode !== "none" && (
        <button
          type="button"
          className="workspace-create-button"
          onClick={() => setShowWorkspaceForm(true)}
        >
          Create another workspace
        </button>
        )}
        <nav className="primary-nav" aria-label="Primary navigation">
          {navigation
            .filter((item) => {
              if (item.id === "workspace") return canAdminister;
              if (item.id === "operations") return user.platformAdmin;
              return true;
            })
            .map((item) => (
              <button
                type="button"
                key={item.id}
                className={`nav-link${activePage === item.id ? " nav-link-active" : ""}`}
                aria-current={activePage === item.id ? "page" : undefined}
                onClick={() => setPage(item.id)}
              >
                {item.label}
              </button>
            ))}
        </nav>
        <div className="sidebar-footer">
          <div className="user-summary">
            <span className="user-avatar" aria-hidden="true">
              {user.name.slice(0, 1).toUpperCase()}
            </span>
            <span className="user-name" title={user.name}>{user.name}</span>
          </div>
          <button type="button" className="sign-out-button" onClick={onSignOut}>Log out</button>
        </div>
      </aside>

      <div className="dashboard-main">
        <header className="topbar">
          <div>
            <span className="topbar-workspace">{workspace.name}</span>
            <span className="topbar-separator" aria-hidden="true">/</span>
            <span>{navigation.find((item) => item.id === activePage)?.label}</span>
          </div>
          <div className="topbar-actions">
            <span className="role-summary">
              {authConfig.mode === "none" ? "Local" : user.platformAdmin ? "Platform administrator" : workspace.roles.join(", ")}
            </span>
            <button type="button" className="mobile-sign-out" onClick={onSignOut}>Log out</button>
          </div>
        </header>
        <main className="content-area">
          {error && <p className="notice notice-error" role="alert">{error}</p>}
          {showWorkspaceForm ? (
            <section className="page-section" aria-labelledby="create-workspace-title">
              <div className="page-heading">
                <div>
                  <p className="eyebrow">Workspace setup</p>
                  <h1 id="create-workspace-title">Create another workspace</h1>
                  <p className="muted-copy">
                    New workspaces start isolated with you as their administrator.
                  </p>
                </div>
              </div>
              <form className="form-card workspace-creation-card" onSubmit={(event) => void createWorkspace(event)}>
                <label>
                  New workspace name
                  <input
                    value={workspaceName}
                    onChange={(event) => setWorkspaceName(event.target.value)}
                    maxLength={255}
                    required
                  />
                </label>
                <label>
                  New workspace description
                  <textarea
                    value={workspaceDescription}
                    onChange={(event) => setWorkspaceDescription(event.target.value)}
                    maxLength={2000}
                    rows={3}
                  />
                </label>
                {workspaceCreateError && (
                  <p className="notice notice-error" role="alert">{workspaceCreateError}</p>
                )}
                <div className="form-actions">
                  <button
                    type="submit"
                    className="button button-primary"
                    disabled={creatingWorkspace}
                  >
                    {creatingWorkspace ? "Creating workspace…" : "Create workspace"}
                  </button>
                  <button
                    type="button"
                    className="button button-secondary"
                    onClick={() => setShowWorkspaceForm(false)}
                  >
                    Cancel
                  </button>
                </div>
              </form>
            </section>
          ) : (
          <div key={workspace.id} className="workspace-content">
            {activePage === "chat" && (
              <ChatPage
                request={request}
                canQuery={user.platformAdmin || workspace.permissions.includes("documents:query")}
              />
            )}
            {activePage === "documents" && (
              <DocumentsPage
                request={request}
                workspaceId={workspace.id}
                roles={workspace.roles}
                permissions={user.platformAdmin
                  ? ["documents:read", "documents:query", "documents:upload", "documents:update"]
                  : workspace.permissions}
              />
            )}
            {activePage === "workspace" && (
              <WorkspaceAdminPage
                request={request}
                workspace={workspace}
                platformAdmin={user.platformAdmin}
                onWorkspaceUpdated={() => refresh(workspace.id)}
              />
            )}
            {activePage === "account" && <AccountPage request={request} />}
            {activePage === "help" && <HelpPage />}
            {activePage === "operations" && <OperationsPage request={request} />}
          </div>
          )}
        </main>
        <footer className="app-footer">
          <span>
            Built by <a href="https://github.com/patilakshay111" target="_blank" rel="noreferrer">Akshay Patil</a>
          </span>
          <span aria-hidden="true">·</span>
          <a href="https://github.com/patilakshay111/retrieveros-lite" target="_blank" rel="noreferrer">GitHub repo</a>
        </footer>
      </div>
    </div>
  );
}
