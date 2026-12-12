import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { defineConfig, type Plugin } from "vite";

// On `vite build` only: dist/sw.js = a version (a hash of every emitted file name), the shell's
// files, then pwa/sw.js. The shell is the offline page, the manifest, the icons and the entry chunk
// with its static imports and CSS.
function serviceWorker(): Plugin {
  return {
    name: "outbound-service-worker",
    apply: "build",
    generateBundle(_options, bundle) {
      const names = Object.keys(bundle).sort();
      const shell = new Set<string>(["offline.html", "offline.css", "offline.js", "manifest.webmanifest", "icon-192.png", "icon-512.png", "icon-maskable-512.png"]);
      const add = (name: string) => {
        const item = bundle[name];
        if (!item || shell.has(name)) return;
        shell.add(name);
        if (item.type === "chunk") {
          item.imports.forEach(add);
          item.viteMetadata?.importedCss.forEach(add);
        }
      };
      Object.values(bundle).forEach((item) => {
        if (item.type === "chunk" && item.isEntry) add(item.fileName);
      });
      // The version changes with any built file's name, the worker's own text, or a cached file from
      // public/ (whose names never change), so an edited offline page reaches every device too.
      const template = readFileSync("pwa/sw.js", "utf8");
      const hash = createHash("sha256").update(names.join("\n")).update(template);
      for (const name of [...shell].sort()) if (!bundle[name]) hash.update(readFileSync(`public/${name}`));
      const version = hash.digest("hex").slice(0, 12);
      const list = [...shell].sort().map((n) => "/" + n);
      const head = `const VERSION = ${JSON.stringify(version)};\nconst SHELL = ${JSON.stringify(list)};\n`;
      this.emitFile({ type: "asset", fileName: "sw.js", source: head + template });
    },
  };
}

// web4, the dual-mode redesign, runs on :5176 and forwards /api to the Python server.
const target = process.env.API_TARGET ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), tailwindcss(), serviceWorker()],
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
