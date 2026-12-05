export type AuthMode = "keycloak" | "google" | "apikey" | "none";

export interface AuthConfig {
  url: string;
  realm: string;
  clientId: string;
  mode: AuthMode;
  googleClientId: string;
}

const rawMode = (import.meta.env.VITE_AUTH_MODE ?? "keycloak").toLowerCase();
const mode: AuthMode =
  rawMode === "google" || rawMode === "apikey" || rawMode === "none" ? rawMode : "keycloak";

export const authConfig: AuthConfig = {
  url: (import.meta.env.VITE_KEYCLOAK_URL ?? "http://localhost:8080").replace(/\/+$/, ""),
  realm: import.meta.env.VITE_KEYCLOAK_REALM ?? "retrieveros",
  clientId: import.meta.env.VITE_KEYCLOAK_CLIENT_ID ?? "retrieveros-web",
  mode,
  googleClientId: import.meta.env.VITE_GOOGLE_CLIENT_ID ?? "",
};
