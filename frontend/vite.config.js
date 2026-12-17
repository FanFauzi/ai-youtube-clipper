import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { env } from 'node:process'

// https://vite.dev/config/
export default defineConfig({
  devtools: env.CLIPFORGE_DEVTOOLS === '1' ? { apply: 'serve' } : false,
  plugins: [react()],
})
