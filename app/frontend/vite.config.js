import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

// Frontend calls VITE_API_URL directly when set (see app/frontend/.env).
// When VITE_API_URL is empty, Vite proxies /api to the local Python server on port 8000.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  return {
    plugins: [react()],
    server: {
      port: 5173,
      proxy: {
        "/api": {
          target: env.VITE_API_URL || "http://127.0.0.1:8000",
          changeOrigin: false,
        },
      },
    },
  };
});
