import {readFileSync} from 'node:fs'
import {defineConfig} from 'vite'

// All three browser runtime packages ship MIT licenses. Preserve their exact
// notices in the browser-delivered bundle, including after minification.
const runtime = ['react', 'react-dom', 'scheduler']
const licenses = [...new Set(runtime.map(name =>
  readFileSync(new URL(`./node_modules/${name}/LICENSE`, import.meta.url), 'utf8').trim()
))]
const banner = `/*! Browser runtime: React, React DOM and Scheduler\n${licenses.join('\n\n')}\n*/`
export default defineConfig({
  server:{host:'127.0.0.1',proxy:{'/api':'http://127.0.0.1:8000'}},
  esbuild:{legalComments:'inline'},
  build:{rollupOptions:{output:{banner}}}
})
