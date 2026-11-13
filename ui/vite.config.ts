import { fileURLToPath, URL } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

/**
 * The dev server's pre-bundled dependencies (node_modules/.vite) are shared by every Vite process.
 * A second dev server on another port rebuilds them, and the first one then serves its pages with
 * the old React while cmdk loads the new one: two Reacts, "Invalid hook call" on Ctrl+K, black
 * screen. So `pnpm dev` (port 5173) keeps the default folder and any other port gets its own.
 */
function cacheDirForPort(): string | undefined {
  const args = process.argv;
  const i = args.indexOf("--port");
  const port = i >= 0 ? args[i + 1] : args.find((a) => a.startsWith("--port="))?.split("=")[1];
  return port && port !== "5173" ? `node_modules/.vite-${port}` : undefined;
}

const cacheDir = cacheDirForPort();

export default defineConfig({
  ...(cacheDir ? { cacheDir } : {}),
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@contracts": fileURLToPath(new URL("../contracts", import.meta.url)),
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  server: {
    fs: { allow: [".."] },
  },
});
