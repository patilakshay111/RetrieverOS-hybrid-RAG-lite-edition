import Keycloak from "keycloak-js";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { ApiError, apiRequest } from "../api/client";
import type { ApiRequest } from "../api/types";
import { authConfig } from "./authConfig";

export type AuthStatus = "loading" | "authenticated" | "unauthenticated" | "error";

export interface AuthUser {
  id: string;
  name: string;
  email?: string;
  platformAdmin: boolean;
}

export interface OidcClient {
  authenticated?: boolean;
  token?: string;
  tokenParsed?: {
    sub?: string;
    name?: string;
    preferred_username?: string;
    email?: string;
    realm_access?: { roles?: string[] };
  };
  idTokenParsed?: {
    sub?: string;
    name?: string;
    preferred_username?: string;
    email?: string;
    realm_access?: { roles?: string[] };
  };
  init(options: {
    onLoad: "check-sso";
    flow: "standard";
    pkceMethod: "S256";
    checkLoginIframe: false;
  }): Promise<boolean>;
  login(): Promise<void>;
  logout(): Promise<void>;
  register(): Promise<void>;
  loginWithGoogle(): Promise<void>;
  forgotPassword(): Promise<void>;
  updateToken(minValidity: number): Promise<boolean>;
  clearToken(): void;
}

interface AuthContextValue {
  status: AuthStatus;
  user: AuthUser | null;
  error: string | null;
  login(): Promise<void>;
  logout(): Promise<void>;
  register(): Promise<void>;
  loginWithGoogle(): Promise<void>;
  forgotPassword(): Promise<void>;
  loginWithApiKey(key: string): Promise<void>;
  request: ApiRequest;
}

const AuthContext = createContext<AuthContextValue | null>(null);
const API_KEY_STORAGE = "retrieveros-lite.apikey";
const GOOGLE_TOKEN_STORAGE = "retrieveros-lite.google-id-token";

function decodeJwtPayload(token: string): Record<string, unknown> | null {
  try {
    const parts = token.split(".");
    if (parts.length < 2) return null;
    const payload = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    return JSON.parse(atob(payload));
  } catch {
    return null;
  }
}

function googleUserFromToken(idToken: string): AuthUser | null {
  const claims = decodeJwtPayload(idToken);
  const sub = typeof claims?.sub === "string" ? claims.sub : null;
  if (!sub) return null;
  const email = typeof claims?.email === "string" ? claims.email : undefined;
  const name =
    (typeof claims?.name === "string" && claims.name) || email || "Workspace member";
  return { id: `google:${sub}`, name, email, platformAdmin: true };
}

// --- LITE provider: Google GIS ID token or single-user API key, no Keycloak ---
function LiteAuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<AuthUser | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [token, setToken] = useState<string | null>(null);

  useEffect(() => {
    if (authConfig.mode === "google") {
      const stored = sessionStorage.getItem(GOOGLE_TOKEN_STORAGE);
      if (stored) {
        const u = googleUserFromToken(stored);
        if (u) {
          setToken(stored);
          setUser(u);
          setStatus("authenticated");
          return;
        }
        sessionStorage.removeItem(GOOGLE_TOKEN_STORAGE);
      }
      setStatus("unauthenticated");
      return;
    }
    // apikey mode
    const stored = localStorage.getItem(API_KEY_STORAGE);
    if (stored) {
      setToken(`apikey:${stored}`);
      setUser({ id: "local", name: "Local user", platformAdmin: true });
      setStatus("authenticated");
    } else {
      setStatus("unauthenticated");
    }
  }, []);

  const request = useCallback<ApiRequest>(
    async <T,>(path: string, init: RequestInit = {}, workspaceId?: string) => {
      if (!token) throw new ApiError("Sign in first.", 401);
      try {
        // Local single-user API has no workspaces table requirement when
        // DATABASE_URL is unset; pass workspace only when we have one.
        return await apiRequest<T>(path, init, token, workspaceId);
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) {
          setUser(null);
          setToken(null);
          setStatus("unauthenticated");
        }
        throw e;
      }
    },
    [token],
  );

  const loginWithGoogle = useCallback(async () => {
    setError(null);
    if (!authConfig.googleClientId) {
      const msg = "Set VITE_GOOGLE_CLIENT_ID to enable Google sign-in.";
      setError(msg);
      throw new Error(msg);
    }
    // Load Google Identity Services once.
    await new Promise<void>((resolve, reject) => {
      if ((window as any).google?.accounts?.oauth2) return resolve();
      const s = document.createElement("script");
      s.src = "https://accounts.google.com/gsi/client";
      s.async = true;
      s.onload = () => resolve();
      s.onerror = () => reject(new Error("Google sign-in script failed to load."));
      document.head.appendChild(s);
    });
    const idToken: string = await new Promise((resolve, reject) => {
      try {
        const client = (window as any).google.accounts.oauth2.initTokenClient({
          client_id: authConfig.googleClientId,
          scope: "openid email profile",
          callback: () => {},
        });
        // Use credential (ID token) flow via One Tap-style prompt:
        (window as any).google.accounts.id.initialize({
          client_id: authConfig.googleClientId,
          callback: (resp: any) => {
            if (resp?.credential) resolve(resp.credential as string);
            else reject(new Error("Google did not return an ID token."));
          },
        });
        (window as any).google.accounts.id.prompt((n: any) => {
          if (n?.isNotDisplayed?.() || n?.isSkippedMoment?.()) {
            // Fall back to OAuth popup if One Tap is blocked.
            client.requestAccessToken();
            reject(new Error("Google One Tap was blocked. Allow popups and retry."));
          }
        });
      } catch (e) {
        reject(e instanceof Error ? e : new Error("Google sign-in failed."));
      }
    });
    const u = googleUserFromToken(idToken);
    if (!u) throw new Error("Google did not return a valid identity.");
    sessionStorage.setItem(GOOGLE_TOKEN_STORAGE, idToken);
    setToken(idToken);
    setUser(u);
    setStatus("authenticated");
  }, []);

  const loginWithApiKey = useCallback(async (key: string) => {
    const clean = key.trim();
    if (!clean) throw new Error("API key cannot be empty.");
    localStorage.setItem(API_KEY_STORAGE, clean);
    setToken(`apikey:${clean}`);
    setUser({ id: "local", name: "Local user", platformAdmin: true });
    setStatus("authenticated");
  }, []);

  const login = useCallback(async () => {
    if (authConfig.mode === "google") return loginWithGoogle();
    const msg = "Enter your API key below to sign in (single-user lite mode).";
    setError(msg);
    throw new Error(msg);
  }, [loginWithGoogle]);

  const logout = useCallback(async () => {
    sessionStorage.removeItem(GOOGLE_TOKEN_STORAGE);
    localStorage.removeItem(API_KEY_STORAGE);
    setToken(null);
    setUser(null);
    setStatus("unauthenticated");
  }, []);

  const value = useMemo(
    () => ({
      status,
      user,
      error,
      login,
      logout,
      register: async () => {
        throw new Error("Sign-up is disabled in lite mode.");
      },
      loginWithGoogle,
      forgotPassword: async () => {
        throw new Error("Password reset is disabled in lite mode.");
      },
      loginWithApiKey,
      request,
    }),
    [status, user, error, login, logout, loginWithGoogle, loginWithApiKey, request],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

// NO-AUTH clean RAG with per-user keys: no login, but every caller pastes their
// own provider API key, which becomes their private identity (docs, keys,
// provider choice isolate per key). Stored only in this browser.
const USER_KEY_STORAGE = "retrieveros-lite.userkey";

function NoneAuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => {
    const stored = localStorage.getItem(USER_KEY_STORAGE);
    return stored ? `apikey:${stored}` : null;
  });
  const [status, setStatus] = useState<AuthStatus>(() =>
    localStorage.getItem(USER_KEY_STORAGE) ? "authenticated" : "unauthenticated",
  );
  const [user, setUser] = useState<AuthUser | null>(() =>
    localStorage.getItem(USER_KEY_STORAGE)
      ? { id: "key", name: "Local user", platformAdmin: false }
      : null,
  );
  const [error, setError] = useState<string | null>(null);

  const request = useCallback<ApiRequest>(
    async <T,>(path: string, init: RequestInit = {}, workspaceId?: string) => {
      if (!token) throw new ApiError("Add your API key first.", 401);
      return apiRequest<T>(path, init, token, workspaceId);
    },
    [token],
  );

  const loginWithApiKey = useCallback(async (key: string) => {
    const clean = key.trim();
    if (clean.length < 8)
      throw new Error("Paste a valid provider API key (at least 8 characters).");
    localStorage.setItem(USER_KEY_STORAGE, clean);
    setToken(`apikey:${clean}`);
    setUser({ id: "key", name: "Local user", platformAdmin: false });
    setError(null);
    setStatus("authenticated");
  }, []);

  const logout = useCallback(async () => {
    localStorage.removeItem(USER_KEY_STORAGE);
    setToken(null);
    setUser(null);
    setStatus("unauthenticated");
  }, []);

  const value = useMemo(
    () => ({
      status,
      user,
      error,
      login: async () => {
        throw new Error("Use your provider API key to sign in.");
      },
      logout,
      register: async () => {
        throw new Error("Sign-up is disabled.");
      },
      loginWithGoogle: async () => {
        throw new Error("Google sign-in is disabled.");
      },
      forgotPassword: async () => {
        throw new Error("Password reset is disabled.");
      },
      loginWithApiKey,
      request,
    }),
    [status, user, error, logout, loginWithApiKey, request],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

function createOidcClient(): OidcClient {
  const client = new Keycloak(authConfig);
  const origin = typeof window !== "undefined" ? window.location.origin : "";
  const redirectUri = `${origin}/`;
  return {
    get authenticated() {
      return client.authenticated;
    },
    get token() {
      return client.token;
    },
    get tokenParsed() {
      return client.tokenParsed;
    },
    get idTokenParsed() {
      return client.idTokenParsed;
    },
    init: (options) => client.init({ ...options, redirectUri }),
    login: () => client.login({ redirectUri }),
    logout: () => client.logout(),
    register: () => client.register({ redirectUri }),
    loginWithGoogle: () => (client as any).login({ idpHint: "google", redirectUri }),
    forgotPassword: () => {
      const resetUrl = new URL(
        `${authConfig.url}/realms/${authConfig.realm}/login-actions/reset-credentials`,
      );
      resetUrl.searchParams.set("client_id", authConfig.clientId);
      resetUrl.searchParams.set("redirect_uri", redirectUri);
      resetUrl.searchParams.set("scope", "openid");
      window.location.assign(resetUrl.toString());
      return Promise.resolve();
    },
    updateToken: (minValidity) => client.updateToken(minValidity),
    clearToken: () => client.clearToken(),
  };
}

const defaultClient = createOidcClient();

function getUser(client: OidcClient): AuthUser | null {
  const claims = client.idTokenParsed ?? client.tokenParsed;
  const id = claims?.sub;
  if (!id) return null;
  return {
    id,
    name:
      claims?.name ?? claims?.preferred_username ?? claims?.email ?? "Workspace member",
    email: claims?.email,
    platformAdmin: claims?.realm_access?.roles?.includes("platform-admin") ?? false,
  };
}

export function AuthProvider({
  children,
  client = defaultClient,
}: {
  children: ReactNode;
  client?: OidcClient;
}) {
  // LITE: bypass Keycloak entirely for no-auth / google / apikey deployments.
  // Branch without hooks to keep Rules-of-Hooks valid.
  if (authConfig.mode === "none") {
    return <NoneAuthProvider>{children}</NoneAuthProvider>;
  }
  if (authConfig.mode !== "keycloak") {
    return <LiteAuthProvider>{children}</LiteAuthProvider>;
  }
  return <KeycloakAuthProvider client={client}>{children}</KeycloakAuthProvider>;
}

function KeycloakAuthProvider({
  children,
  client,
}: {
  children: ReactNode;
  client: OidcClient;
}) {

  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<AuthUser | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    client
      .init({ onLoad: "check-sso", flow: "standard", pkceMethod: "S256", checkLoginIframe: false })
      .then(() => {
        if (!active) return;
        const authenticatedUser = client.authenticated ? getUser(client) : null;
        if (client.authenticated && !authenticatedUser) {
          client.clearToken();
          setStatus("error");
          setError("The identity provider did not return a valid user identity. Try signing in again.");
          return;
        }
        setUser(authenticatedUser);
        setStatus(authenticatedUser ? "authenticated" : "unauthenticated");
      })
      .catch(() => {
        if (!active) return;
        setStatus("error");
        setError("Unable to initialize secure sign-in. Check the identity provider and retry.");
      });
    return () => {
      active = false;
    };
  }, [client]);

  const clearSession = useCallback(() => {
    client.clearToken();
    setUser(null);
    setStatus("unauthenticated");
    setError(null);
  }, [client]);

  const login = useCallback(async () => {
    client.clearToken();
    setError(null);
    try {
      await client.login();
    } catch {
      const message = "Unable to start secure sign-in. Check the identity provider and retry.";
      setError(message);
      setStatus("error");
      throw new Error(message);
    }
  }, [client]);

  const register = useCallback(async () => {
    client.clearToken();
    setError(null);
    try {
      await client.register();
    } catch {
      const message = "Unable to open the sign-up page. Check the identity provider and retry.";
      setError(message);
      setStatus("error");
      throw new Error(message);
    }
  }, [client]);

  const loginWithGoogle = useCallback(async () => {
    client.clearToken();
    setError(null);
    try {
      await (client as any).login({ idpHint: "google" });
    } catch {
      const message = "Unable to start sign-in with Google. Check the identity provider and retry.";
      setError(message);
      setStatus("error");
      throw new Error(message);
    }
  }, [client]);

  const forgotPassword = useCallback(async () => {
    try {
      await client.forgotPassword();
    } catch {
      const message = "Unable to open the password reset page. Check the identity provider and retry.";
      setError(message);
      setStatus("error");
      throw new Error(message);
    }
  }, [client]);

  const logout = useCallback(async () => {
    try {
      await client.logout();
      clearSession();
    } catch {
      const message = "Unable to complete sign-out. Please retry.";
      setError(message);
      setStatus("error");
      throw new Error(message);
    }
  }, [clearSession, client]);

  const getAccessToken = useCallback(async () => {
    if (!client.authenticated || !client.token) {
      clearSession();
      throw new ApiError("Your session has expired. Sign in again.", 401);
    }
    try {
      await client.updateToken(30);
    } catch {
      clearSession();
      throw new ApiError("Your session has expired. Sign in again.", 401);
    }
    if (!client.authenticated || !client.token) {
      clearSession();
      throw new ApiError("Your session has expired. Sign in again.", 401);
    }
    return client.token;
  }, [clearSession, client]);

  const request = useCallback<ApiRequest>(
    async <T,>(path: string, init: RequestInit = {}, workspaceId?: string) => {
      const token = await getAccessToken();
      try {
        return await apiRequest<T>(path, init, token, workspaceId);
      } catch (requestError) {
        if (requestError instanceof ApiError && requestError.status === 401) clearSession();
        throw requestError;
      }
    },
    [clearSession, getAccessToken],
  );

  const loginWithApiKey = useCallback(async () => {
    throw new Error("API-key login is only available in lite auth mode.");
  }, []);

  const value = useMemo(
    () => ({ status, user, error, login, logout, register, loginWithGoogle, forgotPassword, loginWithApiKey, request }),
    [status, user, error, login, logout, register, loginWithGoogle, forgotPassword, loginWithApiKey, request],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used within AuthProvider.");
  return value;
}
