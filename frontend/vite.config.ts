import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: {
    // The barcode reader is the only large part, and it's loaded when someone scans
    chunkSizeWarningLimit: 600,
    // Small files built into the page as data: addresses would be blocked by
    // the server's security policy
    assetsInlineLimit: 0,
  },
  server: {
    // `npm run dev` shows changes as you make them, with the API running separately
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
  test: {
    environment: 'jsdom',
    setupFiles: './src/test-setup.ts',
    css: false,
  },
});
