import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import path from "path";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const key = env.API_KEY || env.VITE_API_KEY || "";
  return {
    plugins: [react(), tailwindcss()],
    resolve: { alias: { "@": path.resolve(__dirname, "src") } },
    build: {
      rollupOptions: { output: { manualChunks: { charts: ["recharts"], vendor: ["react", "react-dom", "react-router-dom", "@tanstack/react-query"] } } },
    },
    server: {
      port: 5173,
      // Dev proxy mirrors the nginx container: it injects X-API-Key server-side (EventSource cannot send headers).
      proxy: { "/api": { target: "http://localhost:8000", changeOrigin: true, headers: key ? { "X-API-Key": key } : {} } },
    },
  };
});
