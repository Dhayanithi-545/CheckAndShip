// Talks to the Python backend. The session lives in an HttpOnly cookie, so no token is handled here.
import { API_BASE, CROSS_ORIGIN } from "./config.js";

export const apiUrl = (path) => `${API_BASE}/api${path}`;

export async function api(path, { method = "GET", body, zip } = {}) {
  const headers = zip ? { "Content-Type": "application/zip" } : body ? { "Content-Type": "application/json" } : {};
  let res;
  try {
    res = await fetch(apiUrl(path), {
      method,
      headers,
      credentials: CROSS_ORIGIN ? "include" : "same-origin",
      body: zip ?? (body ? JSON.stringify(body) : undefined),
    });
  } catch {
    throw new Error(`Cannot reach the Check&Ship server${API_BASE ? ` at ${API_BASE}` : ""}. Is it running?`);
  }
  const data = await res.json().catch(() => null);
  if (res.status === 401 && !path.startsWith("/auth/")) window.dispatchEvent(new Event("csh:logout"));
  if (!res.ok) {
    const error = new Error(data?.error || `Request failed (${res.status})`);
    error.status = res.status;
    throw error;
  }
  return data;
}
