import { defineConfig } from '@playwright/test'

const CI = Boolean(process.env.CI)

/* The real API, on a throwaway database with invented reports and stand-in models. Locally the tests
   use the installed Edge, so there is no browser to download. */
export default defineConfig({
  testDir: 'e2e',
  fullyParallel: true,
  workers: 4,
  expect: { timeout: 15_000 }, // the first page loads compete with browsers starting up
  forbidOnly: CI,
  reporter: CI ? 'github' : 'list',
  use: {
    baseURL: 'http://localhost:4174',
    channel: CI ? undefined : 'msedge',
    trace: 'retain-on-failure',
  },
  webServer: [
    {
      command: 'uv run python tests/e2e_server.py',
      cwd: '../backend',
      url: 'http://127.0.0.1:8001/health/ready',
    },
    {
      command: 'npm run build && npm run preview -- --port 4174 --strictPort',
      url: 'http://localhost:4174',
      env: { API_URL: 'http://127.0.0.1:8001' },
    },
  ],
})
