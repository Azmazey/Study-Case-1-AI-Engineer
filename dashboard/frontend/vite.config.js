import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Mode dev: `npm run dev` (port 5173) meneruskan /api ke FastAPI di port 8000.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": { target: "http://127.0.0.1:8000", changeOrigin: true } },
  },
  build: { outDir: "dist", emptyOutDir: true },
});
