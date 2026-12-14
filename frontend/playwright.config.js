// Browser tests for the coach and player workflows. They run against a Django server that serves the built page
// (npm run build) on a throw-away database with the synthetic demo accounts: see docs/testing.md.
import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  workers: 1,               // the tests share one database and run in order
  retries: 0,
  reporter: [['list']],
  use: {
    baseURL: process.env.E2E_BASE_URL || 'http://127.0.0.1:8020',
    channel: process.env.E2E_CHANNEL || undefined,   // msedge on a Windows computer without the Playwright browsers
    viewport: { width: 1440, height: 900 },
    trace: 'off',
  },
});
