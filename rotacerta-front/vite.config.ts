import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': path.resolve(import.meta.dirname, './src'),
    },
  },
  build: {
    // Bibliotecas fora do código do app: o bundle único passava de 500 kB, e o vendor muda
    // menos que as páginas, então fica no cache do navegador entre as versões.
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            { name: 'react', test: /node_modules[\\/](react|react-dom|react-router|scheduler)[\\/]/, priority: 2 },
            { name: 'vendor', test: /node_modules/, priority: 1 },
          ],
        },
      },
    },
  },
  server: {
    // Desenvolvimento local: a API roda no Docker, atrás do nginx com certificado autoassinado.
    proxy: {
      '/api': { target: 'https://127.0.0.1', changeOrigin: true, secure: false },
    },
  },
})
