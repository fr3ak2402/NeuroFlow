import { defineConfig } from 'vite';
import { svelte } from '@sveltejs/vite-plugin-svelte';
import tailwindcss from '@tailwindcss/vite';

// npm run dev: the frontend on http://localhost:5173, the API of `neuroflow --web` (port 8765) behind /api.
export default defineConfig({
  plugins: [tailwindcss(), svelte()],
  build: {
    outDir: '../src/neuroflow/static',
    emptyOutDir: true,
    chunkSizeWarningLimit: 1500,
  },
  server: {
    proxy: {
      '/api': { target: 'http://127.0.0.1:8765', ws: true },
    },
  },
});
