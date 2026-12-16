import { fileURLToPath } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import vue from '@vitejs/plugin-vue'
import { loadEnv } from 'vite'
import { defineConfig } from 'vitest/config'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, import.meta.dirname, '')
  const email = env.DEV_USER_EMAIL
  return {
    plugins: [vue(), tailwindcss()],
    resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
    server: {
      proxy: {
        '/api': {
          target: env.DEV_API_URL || 'http://127.0.0.1:8000',
          headers: email ? { 'Cf-Access-Authenticated-User-Email': email } : undefined,
        },
      },
    },
    test: { environment: 'jsdom', include: ['src/**/*.test.ts'] },
  }
})
