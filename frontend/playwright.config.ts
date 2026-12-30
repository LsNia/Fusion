import { defineConfig } from '@playwright/test'
import { existsSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const local = (path: string) => fileURLToPath(new URL(path, import.meta.url))
const venv = local(process.platform === 'win32' ? '../.venv/Scripts/python.exe' : '../.venv/bin/python')
const python = process.env.FUSION_TEST_PYTHON || (existsSync(venv) ? venv : 'python')
function loopbackPort(key: string, fallback: number): number {
  const raw = process.env[key] ?? String(fallback)
  const port = Number(raw)
  if (!/^\d+$/.test(raw) || !Number.isInteger(port) || port < 1024 || port > 65535)
    throw new Error(`${key} must name a numeric TCP port between 1024 and 65535`)
  return port
}

const apiPort = loopbackPort('FUSION_TEST_API_PORT', 18641)
const webPort = loopbackPort('FUSION_TEST_WEB_PORT', 18642)
if (apiPort === webPort) throw new Error('E2E API and web ports must differ')
const api = `http://127.0.0.1:${apiPort}`
const origin = `http://127.0.0.1:${webPort}`

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  workers: 1,
  timeout: 45_000,
  use: {
    baseURL: origin,
    // Legacy journey fixtures represent a browser that already explicitly opted out.
    // visit-warning.spec.ts overrides with a clean storageState for real first visits.
    storageState: { cookies: [], origins: [{ origin, localStorage: [{ name: 'velvet-visit-warning-optout', value: '1' }] }] },
    browserName: 'chromium',
    channel: process.env.FUSION_TEST_BROWSER_CHANNEL || undefined,
    screenshot: 'only-on-failure',
    serviceWorkers: 'block',
  },
  webServer: [
    {
      command: `"${python}" -B "${local('./e2e/serve_api.py')}"`,
      cwd: local('../backend/'),
      env: { FUSION_TEST_API_PORT: String(apiPort), FUSION_TEST_WEB_PORT: String(webPort) },
      url: api + '/api/health',
      timeout: 60_000,
      reuseExistingServer: false,
    },
    {
      command: `node ./node_modules/vite/bin/vite.js --host 127.0.0.1 --port ${webPort} --strictPort`,
      cwd: local('./'),
      env: { API_TARGET: api },
      url: origin,
      timeout: 60_000,
      reuseExistingServer: false,
    },
  ],
})
