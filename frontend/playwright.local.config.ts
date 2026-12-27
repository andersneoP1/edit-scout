import { defineConfig } from '@playwright/test'
import defaults from './playwright.config'

const server = defaults.webServer
if (!server || Array.isArray(server)) throw Error('Требуется один локальный стенд')
export default defineConfig({
  ...defaults,
  testDir: './checks',
  timeout: 240000,
  webServer: { ...server, command: server.command.replace('tests.stand:app', 'tests.local_stand:app') },
  use: { ...defaults.use, trace: 'off', screenshot: 'off' },
})
