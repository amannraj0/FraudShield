import react from "@vitejs/plugin-react";
import tailwind from "@tailwindcss/vite";
import { defineConfig } from "vite";

// In development the API runs on :8000 (`make serve`); the site proxies to it.
const api = process.env.FRAUDSHIELD_API ?? "http://127.0.0.1:8000";
export default defineConfig({
  plugins: [react(), tailwind()],
  server: { proxy: { "/api": api, "/v1": api, "/readyz": api, "/healthz": api, "/metrics": api, "/docs": api, "/openapi.json": api } },
  build: { outDir: "dist", emptyOutDir: true, target: "es2022" },
});
