/// <reference types="vitest/config" />
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      // フロントエンドの baseURL が '/api' なので、
      // '/api/auth/login' → バックエンド 'http://localhost:8000/api/auth/login'
      // バックエンドのルーターも prefix="/api/auth" なので、パスはそのまま転送する
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
        // rewrite 無し: /api/auth/login → http://localhost:8000/api/auth/login (一致)
      },
    },
  },
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: ['./src/tests/setup.ts'],
    css: false,
  },
});
