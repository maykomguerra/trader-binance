import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

// Offline-only. No development proxy, external backend or broker endpoints.
export default defineConfig({
  plugins: [react()],
  server: { host: "127.0.0.1" },
  preview: { host: "127.0.0.1" },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: "./src/test/setup.ts",
    css: true,
  },
});
