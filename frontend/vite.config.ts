import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "dist",
    sourcemap: false,
    chunkSizeWarningLimit: 5000,
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes("node_modules/plotly.js-dist-min")) {
            return "plotly-engine";
          }
          if (id.includes("node_modules/three") || id.includes("node_modules/@react-three")) {
            return "spatial-3d-vendor";
          }
          if (id.includes("node_modules/@xyflow")) {
            return "network-flow-vendor";
          }
          if (id.includes("node_modules/framer-motion")) {
            return "motion-vendor";
          }
          if (id.includes("node_modules/react") || id.includes("node_modules/lucide-react")) {
            return "react-vendor";
          }
        },
      },
    },
  },
});
