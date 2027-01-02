/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin } from 'vite'

const STRICT_CSP =
  "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self' https://api.dexscreener.com https://lite-api.jup.ag; object-src 'none'; base-uri 'self'; form-action 'self'"

// Vite injects inline scripts and styles during development, including the publish preview.
const DEV_CSP =
  "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self' ws: https://api.dexscreener.com https://lite-api.jup.ag; object-src 'none'; base-uri 'self'; form-action 'self'"

function contentSecurityPolicy(): Plugin {
  return {
    name: 'content-security-policy',
    transformIndexHtml: {
      order: 'post',
      handler(html, ctx) {
        const policy = ctx.server ? DEV_CSP : STRICT_CSP
        return html.replace(STRICT_CSP, policy)
      },
    },
  }
}

export default defineConfig({
  plugins: [react(), contentSecurityPolicy()],
  test: {
    environment: 'node',
    include: ['src/**/*.test.ts'],
  },
})
