/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Where the FastAPI backend runs (uvicorn main:api --port 9999).
const BACKEND_URL = process.env.BACKEND_URL ?? 'http://localhost:9999'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // The app calls "/api/...". In development Vite forwards those requests to the
    // backend and strips the "/api" prefix, so the browser only ever talks to one
    // origin (no CORS configuration needed) and the backend routes stay unchanged.
    proxy: {
      '/api': {
        target: BACKEND_URL,
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    css: false,
  },
})
