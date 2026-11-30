import { fileURLToPath, URL } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  base: "/static/storefront/",
  resolve: { alias: { "@": fileURLToPath(new URL(".", import.meta.url)) } },
  server: {
    port: 5173,
    strictPort: true,
    origin: "http://localhost:5173",
    cors: { origin: /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/ },
  },
  build: {
    manifest: true,
    rolldownOptions: { input: fileURLToPath(new URL("main.tsx", import.meta.url)) },
  },
});
