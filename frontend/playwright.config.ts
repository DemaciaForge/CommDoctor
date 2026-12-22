import { defineConfig } from '@playwright/test'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import process from 'node:process'

const backendDataDir = join(tmpdir(), `commdoctor-stage05-e2e-${process.pid}`)
const python = process.platform === 'win32' ? 'python' : 'python3'
const channel = process.env.PLAYWRIGHT_CHANNEL

export default defineConfig({
  testDir: './tests/e2e',
  fullyParallel: false,
  workers: 1,
  timeout: 90_000,
  expect: { timeout: 10_000 },
  reporter: 'list',
  use: {
    baseURL: 'http://127.0.0.1:5173',
    browserName: 'chromium',
    headless: true,
    ...(channel ? { channel } : {}),
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  webServer: [
    {
      command: `${python} main.py`,
      cwd: '../backend',
      url: 'http://127.0.0.1:8000/health',
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        COMMDOC_DATA_DIR: backendDataDir,
        COMMDOC_CORS_ORIGINS: 'http://127.0.0.1:5173',
        COMMDOC_TEACHER_BOOTSTRAP_TOKEN: 'r3-browser-bootstrap-token',
      },
    },
    {
      command: 'npm run dev -- --host 127.0.0.1 --port 5173',
      url: 'http://127.0.0.1:5173/',
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
})
