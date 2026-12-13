import { defineConfig } from '@playwright/test'
import path from 'node:path'

export default defineConfig({
  testDir: './tests',
  timeout: 90_000,
  expect: { timeout: 20_000 },
  fullyParallel: false,
  workers: 1,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    baseURL: 'http://127.0.0.1:5174',
    channel: process.env.PLAYWRIGHT_CHANNEL || 'chrome',
    headless: true,
    viewport: { width: 1440, height: 1000 },
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  webServer: [
    {
      command:
        process.platform === 'win32'
          ? '.\\.venv\\Scripts\\python.exe scripts/run_ui_test_api.py'
          : '.venv/bin/python scripts/run_ui_test_api.py',
      cwd: path.resolve(process.cwd(), '..'),
      url: 'http://127.0.0.1:8002/health',
      reuseExistingServer: !process.env.CI,
      timeout: 90_000,
    },
    {
      command: 'npm run dev -- --port 5174',
      env: { TRAVEL_API_URL: 'http://127.0.0.1:8002' },
      url: 'http://127.0.0.1:5174',
      reuseExistingServer: !process.env.CI,
      timeout: 60_000,
    },
  ],
})
