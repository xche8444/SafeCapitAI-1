import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  // Served behind the main site gateway at /chart/ (prod). Keep this in sync with
  // the nginx `location /chart/` and the api.ts baseURL `/chart-api`.
  base: '/chart/',
  plugins: [react(), tailwindcss()],
  server: {
    // Moved from 3000 -> 3100 to avoid clashing with the SafeCapitAI-1 frontend (port 3000).
    // In dev the app is served at http://localhost:3100/chart/.
    port: 3100,
    proxy: {
      // Match the production prefix so local dev exercises the same contract.
      // Strips /chart-api before forwarding to the Flask backend.
      '/chart-api': {
        target: process.env.VITE_CHART_API_TARGET || 'http://localhost:5001',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/chart-api/, ''),
      },
    },
  },
})
