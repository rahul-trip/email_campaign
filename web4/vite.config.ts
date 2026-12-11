import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// web4, the dual-mode redesign, runs on :5176 and forwards /api to the Python server.
const target = process.env.API_TARGET ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5176, strictPort: true, proxy: { "/api": target, "/fonts": target } },
  build: {
    assetsInlineLimit: 0,
    // The libraries change far less often than the app, so they are their own files and stay cached
    // across releases. Pages are split by the router (router.tsx).
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            { name: "react", test: /node_modules[\\/](react|react-dom|scheduler)[\\/]/ },
            { name: "tanstack", test: /node_modules[\\/]@tanstack[\\/]/ },
            // The staff charts library and what only it needs: loaded with Analytics, never with the app.
            { name: "recharts", test: /node_modules[\\/](recharts|recharts-scale|victory-vendor|d3-[a-z-]+|internmap|decimal\.js-light|react-smooth|react-transition-group|fast-equals|lodash|eventemitter3|tiny-invariant|clsx)[\\/]/ },
            // The feedback panel's screenshot library: loaded only when the camera is pressed.
            { name: "screenshot", test: /node_modules[\\/]modern-screenshot[\\/]/ },
            { name: "vendor", test: /node_modules[\\/]/ },
          ],
        },
      },
    },
  },
});
