import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

function stripCspInDev() {
  return {
    name: "strip-csp-in-dev",
    transformIndexHtml: {
      order: "pre" as const,
      handler(html: string, ctx: { server?: unknown }) {
        if (!ctx.server) return html;
        return html.replace(/<meta\s+http-equiv="Content-Security-Policy"[\s\S]*?\/>/, "");
      },
    },
  };
}

export default defineConfig({
  plugins: [react(), stripCspInDev()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
  },
  preview: {
    host: "127.0.0.1",
    port: 4173,
    strictPort: true,
  },
});
