// End-to-end smoke test: the REAL app (`python -m app --sim`), the built GUI,
// and Google Chrome. A node added at the sim prompt must appear in the GUI.
// Run with `npm run e2e` (it builds first). Needs node-engine's venv.

import { expect, test } from "@playwright/test";
import { spawn, type ChildProcessWithoutNullStreams } from "node:child_process";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

const ROOT = path.resolve(import.meta.dirname, "..", "..");
const PYTHON =
  process.platform === "win32"
    ? path.join(ROOT, "node-engine", ".venv", "Scripts", "python.exe")
    : path.join(ROOT, "node-engine", ".venv", "bin", "python");
const PORT = 8790 + Math.floor(Math.random() * 100);

let app: ChildProcessWithoutNullStreams;
let output = "";

const sim = (command: string) => app.stdin.write(`${command}\n`);

test.beforeAll(async () => {
  app = spawn(PYTHON, ["-m", "app", "--sim", "--no-browser", "--dry-run", "--http-port", String(PORT),
    "--profiles-dir", mkdtempSync(path.join(tmpdir(), "grid-e2e-"))], { cwd: ROOT });
  app.stdout.on("data", (d) => (output += d));
  app.stderr.on("data", (d) => (output += d));
  await expect.poll(() => output, { timeout: 20_000 }).toContain("profiles and settings");
});

test.afterAll(async () => {
  sim("quit");
  await new Promise((r) => setTimeout(r, 1000));
  if (app.exitCode === null) app.kill();
});

test("a node added in the sim appears in the GUI, and lights up when pressed", async ({ page }) => {
  await page.goto(`http://127.0.0.1:${PORT}`);
  await expect(page.getByTestId("connection")).toContainText("Simulated");
  await expect(page.getByTestId("slot-0")).toHaveAttribute("data-node", "");

  sim("add 0 buttons4");
  await expect(page.getByTestId("slot-0")).toHaveAttribute("data-node", "buttons4");
  await expect(page.getByTestId("slot-0")).toContainText("Tap ⌘⇧4");

  sim("press 0 1");
  await expect(page.getByRole("button", { name: /Circle: Hold ⇧ Shift/ })).toHaveAttribute("data-live", "true");
  await expect(page.getByTestId("held")).toContainText("Shift");

  sim("remove 0");
  await expect(page.getByTestId("slot-0")).toHaveAttribute("data-node", "");
  await expect(page.getByTestId("held")).toContainText("No keys");
});

test("an edit in the side panel is saved and changes what the engine does", async ({ page }) => {
  await page.goto(`http://127.0.0.1:${PORT}`);
  sim("add 0 buttons4");
  await page.getByRole("button", { name: /Triangle: Tap/ }).click();
  const panel = page.getByTestId("side-panel");
  await panel.getByRole("radio", { name: "Type" }).click();
  await panel.getByRole("textbox", { name: "When pressed text" }).fill("hi from the GUI");
  await expect(panel.getByTestId("saved")).toBeVisible();

  // The engine hot-reloaded the profile: pressing the key now types the new text.
  sim("press 0 0");
  sim("release 0 0");
  await expect(page.getByTestId("last-action")).toContainText("Type “hi from the GUI”");
});
