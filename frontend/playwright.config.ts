import { defineConfig, devices } from "@playwright/test";

// Runs against the REAL stack (`docker compose up --build --wait` at the repo root), on desktop AND a mobile viewport.
const port = process.env.WEB_PORT ?? "31850"; // the project's fixed port
const channel = process.env.PW_CHANNEL || undefined; // e.g. "chrome" to reuse a system Chrome locally

export default defineConfig({
  testDir: "./e2e",
  workers: 1, // every test shares one local household
  forbidOnly: !!process.env.CI,
  reporter: [["list"]],
  use: { baseURL: `http://localhost:${port}`, trace: "retain-on-failure", screenshot: "only-on-failure" },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], channel } },
    { name: "mobile", use: { ...devices["Pixel 7"], channel } },
  ],
});
