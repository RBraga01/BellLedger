import { defineConfig } from 'vite'

const api = { '/api': 'http://127.0.0.1:8787' }

export default defineConfig({
  base: './',
  server: { host: '127.0.0.1', port: 5173, strictPort: true, proxy: api },
  preview: { host: '127.0.0.1', port: 4173, strictPort: true, proxy: api },
})
