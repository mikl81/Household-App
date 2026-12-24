import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// In development the backend runs on its own port; in production nginx.conf forwards /api the same way.
const proxy = { '/api': 'http://localhost:8000' };

// base './' keeps asset paths relative, so the built app also opens from a subfolder.
export default defineConfig({
  plugins: [react()],
  base: './',
  server: { proxy },
  preview: { proxy },
});
