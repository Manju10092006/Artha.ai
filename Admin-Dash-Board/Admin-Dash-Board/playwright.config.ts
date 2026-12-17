import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "e2e",
  workers: 1,
  timeout: 60000,
  expect: { timeout: 9000 },
  retries: 0,
  use: {
    actionTimeout: 10000,
    baseURL: process.env.ARTHA_E2E_URL || "http://127.0.0.1:4173",
    launchOptions: { executablePath: process.env.ARTHA_BROWSER },
    reducedMotion: "reduce",
  },
});
