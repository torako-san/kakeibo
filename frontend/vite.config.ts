/// <reference types="vitest/config" />
import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import { apiTarget } from './src/lib/apiTarget.ts'

// 開発中は /api を FastAPI へ転送し、ブラウザからは同一オリジンに見せる。
// 転送先は環境変数 KAKEIBO_API_URL(未指定なら http://127.0.0.1:8000。ローカルの http だけ)
export default defineConfig(({ mode }) => ({
  plugins: [vue()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': { target: apiTarget(loadEnv(mode, '.', 'KAKEIBO_').KAKEIBO_API_URL), changeOrigin: false },
    },
  },
  preview: { host: '127.0.0.1' },
  build: {
    rolldownOptions: {
      output: {
        // ECharts(グラフ)は、描画エンジンの zrender と本体を別チャンクにする(どちらも動的 import で読む)
        codeSplitting: {
          groups: [
            { name: 'zrender', test: /node_modules[\\/]zrender[\\/]/ },
            { name: 'echarts', test: /node_modules[\\/]echarts[\\/]/ },
          ],
        },
      },
    },
  },
  test: {
    environment: 'jsdom',
    include: ['tests/**/*.test.ts'],
    // CSS は既定では空として扱われる。ルールの有無を確かめるテスト(modalLayout.test.ts)のために、app.css だけ実際の内容で読む
    css: { include: [/styles[\\/]app\.css/] },
  },
}))
