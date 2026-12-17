import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "node:path";
const root = path.resolve(import.meta.dirname, "client");
const proxy = {
  "/api": { target: "http://127.0.0.1:8000", changeOrigin: false },
};
export default defineConfig({
  plugins: [react()],
  root,
  css: { postcss: { plugins: [] } },
  server: {
    host: "127.0.0.1",
    strictPort: true,
    proxy,
    cors: false,
    fs: {
      strict: true,
      allow: [root, path.resolve(import.meta.dirname, "node_modules")],
      deny: ["**/.*", "**/*.{key,db,sqlite*,pem}"],
    },
  },
  preview: { host: "127.0.0.1", strictPort: true, proxy, cors: false },
  build: {
    outDir: path.resolve(import.meta.dirname, "dist/public"),
    emptyOutDir: true,
  },
});
