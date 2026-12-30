import { defineConfig } from '@playwright/test'
import { existsSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { resolve,join } from 'node:path'

// Explicit, opt-in UI readability audit. The regular *.spec.ts suite is
// deliberately unchanged. Default to private ports, not the user preview.
const local=(path:string)=>fileURLToPath(new URL(path,import.meta.url))
const venv=local(process.platform==='win32'?'../.venv/Scripts/python.exe':'../.venv/bin/python')
const python=process.env.FUSION_TEST_PYTHON||(existsSync(venv)?venv:'python')
function port(key:string,fallback:number){
  const raw=process.env[key]??String(fallback),n=Number(raw)
  if(!/^\d+$/.test(raw)||!Number.isInteger(n)||n<1024||n>65535)throw new Error(`${key} must name a numeric TCP port between 1024 and 65535`)
  return n
}
const apiPort=port('FUSION_TEST_API_PORT',18651),webPort=port('FUSION_TEST_WEB_PORT',18652)
if(apiPort===webPort)throw new Error('Audit API and web ports must differ')
const api=`http://127.0.0.1:${apiPort}`,baseURL=`http://127.0.0.1:${webPort}`
// Optional production artifact (relative to frontend/, or absolute). With no
// FUSION_WRAP_BUILD, inspect current source using the existing local Vite.
const build=process.env.FUSION_WRAP_BUILD?resolve(local('./'),process.env.FUSION_WRAP_BUILD):undefined
if(build&&!existsSync(join(build,'index.html')))throw new Error('FUSION_WRAP_BUILD must point to a completed local Vite build')
const vite=`node ./node_modules/vite/bin/vite.js ${build?'preview ':''}--host 127.0.0.1 --port ${webPort} --strictPort${build?` --outDir "${build}"`:''}`
export default defineConfig({
  testDir:'./e2e',testMatch:'ui-word-wrap.audit.ts',fullyParallel:false,workers:1,timeout:240_000,
  outputDir:local('../.tmp/qa-wrap-audit-results'),
  use:{baseURL,storageState:{cookies:[],origins:[{origin:baseURL,localStorage:[{name:'velvet-visit-warning-optout',value:'1'}]}]},browserName:'chromium',channel:process.env.FUSION_TEST_BROWSER_CHANNEL||(process.platform==='win32'?'msedge':undefined),screenshot:'only-on-failure',serviceWorkers:'block'},
  webServer:[
    {command:`"${python}" -B "${local('./e2e/serve_api.py')}"`,cwd:local('../backend/'),env:{FUSION_TEST_API_PORT:String(apiPort),FUSION_TEST_WEB_PORT:String(webPort)},url:api+'/api/health',timeout:60_000,reuseExistingServer:false},
    {command:vite,cwd:local('./'),env:{API_TARGET:api},url:baseURL,timeout:60_000,reuseExistingServer:false},
  ],
})
