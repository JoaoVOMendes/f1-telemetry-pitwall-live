import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const BACKEND = process.env.PITWALL_BACKEND ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: true,
    port: 5174,
    proxy: {
      "/ws": { target: BACKEND, ws: true, changeOrigin: true },
      "/track": { target: BACKEND, changeOrigin: true },
      "/positions_timeline": { target: BACKEND, changeOrigin: true },
      "/strategy": { target: BACKEND, changeOrigin: true },
      "/health": { target: BACKEND, changeOrigin: true },
      "/sessions": { target: BACKEND, changeOrigin: true },
      "/tts": { target: BACKEND, changeOrigin: true },
    },
  },
});
