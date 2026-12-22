import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The frontend finds the backend through VITE_API_URL (see src/lib/config.js and .env.example).
// If VITE_API_URL is empty, `npm run dev` forwards /api to the Python server on 127.0.0.1:8000,
// so the page and the API look like one site.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": { target: "http://127.0.0.1:8000", changeOrigin: false } },
  },
});
