// The panel kit's build: what the server serves every app's panel at /_galaxia/ (application_layer/dashboard/api/apps.py's
// KIT_FILES), into application_layer/dashboard/panel_kit/ -- which the Python package ships (pyproject.toml's
// package-data), as it does the page's build -- or into the folder given (`node build.mjs <folder>`):
//
//   galaxia.js     src/galaxia.js and the protocol's core it is built on (@galaxia/protocol), one plain script
//   kit.js         src/kit.js, as it is (agKit)
//   kit.css        the theme's colours, from the tokens (@galaxia/tokens: theme.css's panelCss)
//   galaxia.d.ts, galaxia-system.d.ts, kit.d.ts   the declarations (gen-kit.mjs writes the first two)
//
// The page's build (application_layer/dashboard/page_build.py) runs it, beside the page's own.
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { panelCss } from "@galaxia/tokens";
import { rolldown } from "rolldown";

const HERE = import.meta.dirname;
export const OUT = path.resolve(HERE, "../../../application_layer/dashboard/panel_kit");

/** kit.css's head: what it is, and where it comes from. */
const CSS_HEAD = `/* The panels' kit's colours: the dashboard's theme, as every app's panel reads it -- served by the host at
   /_galaxia/kit.css, part of the apps' contract, and linked before the panel's own stylesheets. The page around the
   panel sets the theme's colours on the panel's :root once it connects (galaxia.js's applyTheme: the tokens'
   PANEL_COLOURS); these are the same colours, so a panel reads var(--ink) with no fallback of its own and is drawn
   right before then too, in the dark theme as well (galaxia.js marks :root data-ag-theme="dark"). Made from the theme's
   one source, frontend/packages/tokens/theme.css, by frontend/packages/kit/build.mjs: not edited by hand. */
`;

/** galaxia.js: the kit's module and what it imports, bundled into one plain script (no module: a panel loads it with a
 * <script> tag), its doc comment first, as written. */
export async function galaxiaJs() {
  const entry = path.join(HERE, "src", "galaxia.js");
  const source = fs.readFileSync(entry, "utf8");
  const doc = source.slice(0, source.indexOf("*/") + 2);
  const bundle = await rolldown({ input: entry, platform: "browser", treeshake: true, logLevel: "warn" });
  // (strict, as the module it is made of is)
  const { output } = await bundle.generate({ format: "iife", intro: `"use strict";`, minify: false });
  await bundle.close();
  return `${doc}\n${output[0].code.replace(doc, "").replace(/^\s*\n/, "")}`;
}

/** kit.css: the colours a panel is given, light and dark. */
export function kitCss() {
  const require = createRequire(import.meta.url);
  const theme = fs.readFileSync(require.resolve("@galaxia/tokens/theme.css"), "utf8");
  return CSS_HEAD + panelCss(theme);
}

/** Each file built, by its name: its text. */
export async function built() {
  const copy = (f) => fs.readFileSync(path.join(HERE, f), "utf8");
  return {
    "galaxia.js": await galaxiaJs(),
    "kit.js": copy("src/kit.js"),
    "kit.css": kitCss(),
    "galaxia.d.ts": copy("galaxia.d.ts"),
    "galaxia-system.d.ts": copy("galaxia-system.d.ts"),
    "kit.d.ts": copy("kit.d.ts"),
  };
}

if (process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1])) {
  const out = process.argv[2] ? path.resolve(process.argv[2]) : OUT;
  const files = await built();
  fs.mkdirSync(out, { recursive: true });
  for (const [name, text] of Object.entries(files)) fs.writeFileSync(path.join(out, name), text);
  console.log(`built the panel kit into ${out}`);
}
