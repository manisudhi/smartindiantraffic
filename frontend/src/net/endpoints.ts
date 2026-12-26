const ENV_OBJ = (
  import.meta as unknown as {
    env?: { DEV?: boolean; BASE_URL?: string; VITE_BACKEND_URL?: string };
  }
).env;

const BASE_URL = ENV_OBJ?.BASE_URL ?? "/";

export function publicUrl(relPath: string): string {
  const cleanBase = BASE_URL.endsWith("/") ? BASE_URL : `${BASE_URL}/`;
  return `${cleanBase}${relPath.replace(/^\/+/, "")}`;
}

export function resolveConfiguredBackend(): string | null {
  const params = new URLSearchParams(window.location.search);
  const raw = params.get("backend") ?? params.get("api") ?? ENV_OBJ?.VITE_BACKEND_URL;
  if (!raw) return null;
  const trimmed = raw.trim().replace(/\/+$/, "");
  if (!trimmed) return null;
  try {
    const u = new URL(trimmed, window.location.origin);
    if (u.protocol === "http:" || u.protocol === "https:") {
      return u.origin + u.pathname.replace(/\/+$/, "");
    }
  } catch {
    return null;
  }
  return null;
}

export function resolveApiBase(): string {
  const explicit = resolveConfiguredBackend();
  if (explicit) return explicit;
  // Same-origin works for Vite dev proxy (:5173), single-port FastAPI (:8000),
  // Docker deployments, and HTTPS tunnels (e.g., trycloudflare.com).
  if (window.location.protocol === "http:" || window.location.protocol === "https:") {
    return "";
  }
  return "http://localhost:8000";
}

export function resolveWsUrl(path: "/ws" | "/ws/compare"): string {
  const apiBase = resolveApiBase();
  if (apiBase) {
    const wsBase = apiBase.replace(/^http:/i, "ws:").replace(/^https:/i, "wss:");
    return `${wsBase}${path}`;
  }
  if (window.location.protocol === "http:" || window.location.protocol === "https:") {
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    return `${proto}//${window.location.host}${path}`;
  }
  return `ws://localhost:8000${path}`;
}
