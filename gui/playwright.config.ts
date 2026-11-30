import { defineConfig } from "@playwright/test";

// End-to-end smoke test (e2e/smoke.spec.ts): starts the real app with --sim
// and drives your installed Google Chrome, so no browser download is needed.
export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  retries: 0,
  use: { channel: "chrome", headless: true },
  reporter: [["list"]],
});
