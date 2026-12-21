// Talks to the Python backend. The session lives in an HttpOnly cookie, so no token is handled here.
const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/+$/, "");
export const apiUrl = (path) => `${API_BASE}/api${path}`;

export async function api(path, { method = "GET", body, zip } = {}) {
  const headers = zip ? { "Content-Type": "application/zip" } : body ? { "Content-Type": "application/json" } : {};
  const res = await fetch(apiUrl(path), {
    method,
    headers,
    credentials: API_BASE ? "include" : "same-origin",
    body: zip ?? (body ? JSON.stringify(body) : undefined),
  });
  const data = await res.json().catch(() => null);
  if (res.status === 401 && !path.startsWith("/auth/")) window.dispatchEvent(new Event("csh:logout"));
  if (!res.ok) {
    const error = new Error(data?.error || `Request failed (${res.status})`);
    error.status = res.status;
    throw error;
  }
  return data;
}

// The user's own AI key stays in THIS browser only. It is sent with a check and never saved on our server.
const AI_STORAGE = "csh_ai_settings";

export const aiSettings = {
  load() {
    try {
      return JSON.parse(localStorage.getItem(AI_STORAGE)) || null;
    } catch {
      return null;
    }
  },
  save(value) {
    try {
      localStorage.setItem(AI_STORAGE, JSON.stringify(value));
    } catch {
      /* private window: settings last for this visit only */
    }
  },
  clear() {
    try {
      localStorage.removeItem(AI_STORAGE);
    } catch {
      /* nothing to clear */
    }
  },
};

// Tiny hash router: "#/app/reports/123" -> "/app/reports/123". No library needed.
export const go = (path) => {
  window.location.hash = path;
};
