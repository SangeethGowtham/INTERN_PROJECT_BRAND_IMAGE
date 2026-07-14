import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/search': 'http://localhost:5000',
      '/verify_upload': 'http://localhost:5000',
      '/visualize_match': 'http://localhost:5000',
      '/dataset': 'http://localhost:5000',
      '/fortune500': 'http://localhost:5000',
      '/brands': 'http://localhost:5000',
      '/health': 'http://localhost:5000',
    },
  },
})

