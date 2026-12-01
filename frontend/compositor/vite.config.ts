// The platform's front end (application_layer/server/DESIGN.md). Its build goes to application_layer/server/static/, which the server serves
// and the Python package ships; `vite` alone serves it in development, the platform's own routes passed through to
// the platform at GALAXIA_PLATFORM_URL (default: the one ag runs, http://127.0.0.1:4200).
import react from "@vitejs/plugin-react";
import { runnerImport } from "vite";
import { defineConfig, type Plugin } from "vitest/config";

const platform = process.env.GALAXIA_PLATFORM_URL || "http://127.0.0.1:4200";
const VENDOR = ["marked.min.js", "purify.min.js", "xterm.js", "addon-fit.js", "addon-webgl.js"];

/** In development, the vendored scripts the platform puts where index.html says <!--VENDOR--> (server.py's page()). */
const vendorInDev: Plugin = {
  name: "ag-vendor-in-dev",
  apply: "serve",
  transformIndexHtml: (html) =>
    html.replace(
      "<!--VENDOR-->",
      VENDOR.map((f) => `<script src="/vendor/${f}"></script>`).join("\n") +
        '\n<link rel="stylesheet" href="/vendor/xterm.css">',
    ),
};

/** KaTeX's styles (@galaxia/ui's katex.ts) naming its fonts as woff2 only: every browser the page runs in reads woff2, so the
 * woff and ttf copies they also name (40 more files) are left out of the build. Before Vite's own CSS step, which
 * builds in each file a stylesheet names. */
const katexWoff2: Plugin = {
  name: "ag-katex-woff2",
  enforce: "pre",
  transform(code, id) {
    if (!/[\\/]katex[\\/]dist[\\/]katex(\.min)?\.css$/.test(id)) return null;
    return { code: code.replace(/,\s*url\([^)]*\.(?:woff|ttf)\)\s*format\("(?:woff|truetype)"\)/g, ""), map: null };
  },
};

/** The page's own parts drawn into index.html where it says <!--CHROME--> (src/app/server.tsx: src/app/Chrome.tsx's
 * components, rendered in Node), so the browser's parser draws them before the page's script runs and the script finds
 * them there (the App drawing what changes into them: src/app/Live.tsx) -- in the build, and as `vite` serves the page.
 * Drawn from the components at each build, they never part; and a part the App draws into missing from them is an error
 * of the page's (Chrome.tsx's chromePart), which every browser test fails on. */
const CHROME = "<!--CHROME-->";
const chromeInHtml: Plugin = {
  name: "galaxia-chrome-in-html",
  async transformIndexHtml(html, ctx) {
    if (!html.includes(CHROME)) throw new Error(`index.html: no ${CHROME} to draw the page's own parts at`);
    const entry = "/src/app/server.tsx";
    const { render } = (
      ctx.server
        ? await ctx.server.ssrLoadModule(entry)
        : (await runnerImport(`.${entry}`, { configFile: false, logLevel: "error", root: import.meta.dirname })).module
    ) as { render: () => string };
    return html.replace(CHROME, render());
  },
};

export default defineConfig({
  plugins: [react(), vendorInDev, katexWoff2, chromeInHtml],
  build: { outDir: "../../application_layer/server/static", emptyOutDir: true },
  server: {
    host: "127.0.0.1", // as the platform's own address
    proxy: Object.fromEntries(
      // the Host kept as the page's, as the platform's own-page check (server.py's own_page) expects
      ["/api", "/avatars", "/icons", "/manifest.webmanifest", "/vendor", "/views", "/apps", "/_galaxia"].map((p) => [
        p,
        // ws: the page's own connection, /_galaxia/ws (core/galaxia/galaxia.ts)
        { target: platform, changeOrigin: false, ws: true },
      ]),
    ),
  },
  test: {
    include: ["src/**/*.test.{ts,tsx}"],
    environment: "jsdom",
    passWithNoTests: true,
    setupFiles: ["src/vitest.setup.tsx"], // what the features' mounts draw, rendered without the App
  },
});
