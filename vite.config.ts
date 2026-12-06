import path from 'path';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(() => {
  const backendPort = process.env.BACKEND_PORT || '8100';

  const proxy = {
    '/api-proxy': {
      target: 'https://api.polza.ai',
      changeOrigin: true,
      secure: false,
      rewrite: (path: string) => path.replace(/^\/api-proxy/, ''),
    },
    '/api': {
      target: `http://127.0.0.1:${backendPort}`,
      changeOrigin: true,
      secure: false,
      rewrite: (path: string) => path.replace(/^\/api/, ''),
    },
  };

  return {
    server: {
      port: 3000,
      host: '0.0.0.0',
      proxy,
    },
    preview: {
      port: 3000,
      host: '0.0.0.0',
      proxy,
    },
    plugins: [react()],
    resolve: {
      alias: {
        '@': path.resolve(__dirname, '.'),
      },
    },
  };
});
