import { defineConfig } from '@playwright/test'
import { randomUUID } from 'node:crypto'
import path from 'node:path'

const port = 18867
const baseURL = 'http://127.0.0.1:' + port
const root = path.resolve(import.meta.dirname, '..')
const python = process.platform === 'win32' ? '.venv\\Scripts\\python.exe' : '.venv/bin/python'

export default defineConfig({
  testDir: './tests',
  workers: 1,
  forbidOnly: true,
  timeout: 30000,
  reporter: 'list',
  use: {
    baseURL,
    locale: 'ru-RU',
    browserName: 'chromium',
    viewport: { width: 1440, height: 900 },
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
  },
  webServer: {
    cwd: root,
    command:
      python + ' -m uvicorn backend.main:app --host 127.0.0.1 --port ' + port + ' --log-level warning',
    env: { EDITSCOUT_DB: path.join(root, '.runtime', 'tests', randomUUID() + '.sqlite') },
    url: baseURL + '/api/health',
    reuseExistingServer: false,
    timeout: 20000,
  },
})
