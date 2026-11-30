import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig(({ mode }) => ({
  plugins: [react()],
  // The static demo is served from a subdirectory (GitHub Pages), so asset paths are relative.
  base: mode === 'demo' ? './' : '/',
  server: {
    proxy: {
      '/api': {
        target: process.env.API_PROXY_TARGET || 'http://localhost:8000',
        changeOrigin: true,
      }
    }
  }
}))
