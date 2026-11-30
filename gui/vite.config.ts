import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The engine's local server (python -m app). In development, Vite serves the
// GUI with hot reload on :5173 and forwards /api and /ws to the engine, so
// start the app with --dev (it only accepts the dev server's origin then):
//     node-engine/.venv/bin/python -m app --sim --dev --no-browser
//     npm run dev
const ENGINE = "http://127.0.0.1:8737";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: {
    // Committed to git so teammates don't need Node (see gui/README.md).
    outDir: "prebuilt",
    emptyOutDir: true,
  },
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": { target: ENGINE, changeOrigin: true },
      "/ws": { target: ENGINE.replace("http", "ws"), ws: true, changeOrigin: true },
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
  },
});
