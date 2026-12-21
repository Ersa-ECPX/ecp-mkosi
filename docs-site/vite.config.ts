import react from "@vitejs/plugin-react";
import { resolve } from "node:path";
import { defineConfig } from "vite";

// A static single-page site: relative asset paths, so it also opens from a file:// URL or under any path of a static host
// (GitHub Pages serves it under /<repository>/). The Ersa web UI is fetched into src/ersa-ui/ by scripts/fetch-ui.ts.
export default defineConfig({
  base: "./",
  root: "src",
  publicDir: "../public",
  plugins: [react()],
  resolve: { alias: {
    "@ersa/web-ui/tokens.css": resolve(import.meta.dirname, "src/ersa-ui/ersa-tokens.css"),
    "@ersa/web-ui": resolve(import.meta.dirname, "src/ersa-ui/ersa.tsx"),
  } },
  build: { outDir: "../dist", emptyOutDir: true, sourcemap: false, target: "es2022" },
});
