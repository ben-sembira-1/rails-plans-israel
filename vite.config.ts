/// <reference types="vitest/config" />
import { existsSync, readFileSync } from 'node:fs';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

const pkg = JSON.parse(readFileSync(new URL('./package.json', import.meta.url), 'utf8')) as {
  version: string;
};

/**
 * HTTPS for testing on a phone (`npm run dev:https` / `npm run preview:https`, which set DEV_HTTPS=1), with the
 * local certificate from `npm run dev:cert` (scripts/dev-cert.sh, kept in the git-ignored .certs/). Only the dev
 * and preview servers use it; builds never do. See docs/LIVE_LOCATION.md.
 */
function devHttps(): { key: Buffer; cert: Buffer } | undefined {
  if (process.env['DEV_HTTPS'] !== '1') return undefined;
  const key = new URL('./.certs/dev.key', import.meta.url);
  const cert = new URL('./.certs/dev.pem', import.meta.url);
  if (!existsSync(key) || !existsSync(cert)) {
    throw new Error('No local HTTPS certificate: run `npm run dev:cert` first (docs/LIVE_LOCATION.md).');
  }
  return { key: readFileSync(key), cert: readFileSync(cert) };
}

export default defineConfig(({ command }) => {
  const https = command === 'serve' ? devHttps() : undefined;
  return {
    base: '/rails-plans-israel/',
    ...(https ? { server: { https }, preview: { https } } : {}),
    plugins: [react()],
    define: {
      __APP_VERSION__: JSON.stringify(pkg.version),
    },
    test: {
      environment: 'jsdom',
      globals: true,
      setupFiles: ['./src/test/setup.ts'],
      css: false,
    },
  };
});
