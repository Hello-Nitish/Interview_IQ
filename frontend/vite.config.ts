import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
  },
  build: {
    // Never 'dist': frontend/dist holds the shipped vanilla UI, its compiled CSS and fonts, and
    // main.go embeds it. The React port builds to its own folder until it reaches parity.
    outDir: 'build-react',
    emptyOutDir: true,
  },
});
