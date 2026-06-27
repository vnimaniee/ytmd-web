import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// In dev, the Vite server (5173) proxies /api to the FastAPI backend (8000),
// so the browser sees a single origin and the auth cookie flows normally.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://localhost:8000',
    },
  },
  build: {
    outDir: 'dist',
  },
})
