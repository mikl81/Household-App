import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// base './' keeps asset paths relative, so the built app also opens from a subfolder.
export default defineConfig({
  plugins: [react()],
  base: './',
});
