import { defineConfig } from 'vite'

export default defineConfig({
  base: '/',
  build: { target: 'es2022', outDir: 'dist', assetsInlineLimit: 0 },
  test: { include: ['test/**/*.test.ts'], testTimeout: 120000, setupFiles: ['test/setup.ts'] },
} as any)
