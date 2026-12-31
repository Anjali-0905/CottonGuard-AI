import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '^/predict$': 'http://127.0.0.1:8000',
      '^/auth/(register|login|me|logout|weather-location|crop-risk(?:/[^/?]+)?|predictions(?:/[^/?]+)?)(?:[?].*)?$': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: false,
      },
    },
  },
})
