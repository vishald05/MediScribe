import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  envPrefix: 'MEDISCRIBE_PUBLIC_',
  define: { 'import.meta.env.VITE_API_URL': JSON.stringify(process.env.VITE_API_URL || 'http://127.0.0.1:8000') },
  publicDir: false,
  server: { host: '127.0.0.1', port: 5173, fs: { strict: true, allow: ['src', 'index.html', 'node_modules'],
    deny: ['**/.env*', '**/.git/**', '**/data/**', '**/private/**', '**/*.{db,sqlite,sqlite3,pem,key,jsonl,wav,mp3}'] } },
  preview: {host: '127.0.0.1'},
})
