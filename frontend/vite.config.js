import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 开发模式：Vite :5173 → 代理 /api 到 FastAPI :8002（避免跨域）
export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8002',
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist', // FastAPI 从 frontend/dist 托管生产资源
    emptyOutDir: true,
  },
})
