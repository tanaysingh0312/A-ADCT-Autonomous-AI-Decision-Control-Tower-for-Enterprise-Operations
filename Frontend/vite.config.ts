import { defineConfig } from "vite";
import react from "@vitejs/plugin-react-swc";
import path from "path";
import { componentTagger } from "lovable-tagger";

// https://vitejs.dev/config/
export default defineConfig(({ mode }) => ({
  server: {
    host: "0.0.0.0",
    port: 8080,
    allowedHosts: true,
    proxy: {
      "/v1/telemetry": "http://127.0.0.1:8001",
      "/v1/anomaly": "http://127.0.0.1:8002",
      "/v1/ops": "http://127.0.0.1:8003",
      "/v1/risk": "http://127.0.0.1:8004",
      "/v1/cost": "http://127.0.0.1:8005",
      "/v1/critic": "http://127.0.0.1:8006",
      "/v1/orchestrate": "http://127.0.0.1:8007",
      "/v1/execute": "http://127.0.0.1:8008",
      "/v1/audit": "http://127.0.0.1:8009",
    },
    hmr: {
      overlay: false,
    },
  },
  plugins: [react(), mode === "development" && componentTagger()].filter(Boolean),
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
    dedupe: ["react", "react-dom", "react/jsx-runtime", "react/jsx-dev-runtime", "@tanstack/react-query", "@tanstack/query-core"],
  },
}));
