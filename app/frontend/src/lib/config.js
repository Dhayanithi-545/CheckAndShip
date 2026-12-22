// Where the backend lives. The ONLY place the frontend reads its settings.
//
// VITE_API_URL (in app/frontend/.env, or set on the hosting platform at build time):
//   dev:    http://localhost:8000          (backend on your machine)
//   cloud:  https://api.yourdomain.com     (backend on its own URL)
//   empty:  same origin as this page       (backend serves the built frontend, or the Vite dev proxy)
// The backend must list this frontend's address in its FRONTEND_URL setting.
export const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/+$/, "");

// Separate frontend and backend addresses need cookies sent across origins.
export const CROSS_ORIGIN = Boolean(API_BASE) && !API_BASE.startsWith(window.location.origin);

// How often the scan page asks for progress and new trace events.
export const POLL_MS = 2000;
