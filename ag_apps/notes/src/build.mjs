// Bundles the libraries the Notes panel imports into ag_apps/notes/panel/vendor/, each an ES module, with the licenses
// of every package in it beside it: entry.mjs (ProseMirror) into prosemirror.js and prosemirror.LICENSE, and purify.mjs
// (DOMPurify) into purify.js and purify.LICENSE. Run: npm ci && npm run build (here, in ag_apps/notes/src).
import * as esbuild from "esbuild";
import fs from "node:fs";
import path from "node:path";

const vendor = path.resolve(import.meta.dirname, "../panel/vendor");
const BUNDLES = [
  { name: "prosemirror", entry: "entry.mjs", what: "The Notes panel's editor: ProseMirror" },
  { name: "purify", entry: "purify.mjs", what: "What the Notes panel puts in its page made safe: DOMPurify" },
];

for (const { name, entry, what } of BUNDLES) {
  const built = await esbuild.build({
    entryPoints: [path.join(import.meta.dirname, entry)], bundle: true, minify: true, format: "esm",
    target: "es2020", outfile: path.join(vendor, `${name}.js`), metafile: true, legalComments: "none",
    banner: { js: `/* ${what}, bundled by ag_apps/notes/src/build.mjs. Licenses: ${name}.LICENSE */` },
  });

  const packages = new Set();
  for (const file of Object.keys(built.metafile.inputs)) {
    const at = file.lastIndexOf("node_modules/");
    if (at < 0) continue;
    const parts = file.slice(at + "node_modules/".length).split("/");
    packages.add(file.slice(0, at) + "node_modules/" + (parts[0].startsWith("@") ? parts.slice(0, 2) : parts.slice(0, 1)).join("/"));
  }
  const notices = [...packages].sort().map((dir) => {
    const pkg = JSON.parse(fs.readFileSync(path.join(dir, "package.json"), "utf8"));
    const file = fs.readdirSync(dir).find((n) => /^(licen[cs]e|copying)/i.test(n));
    const text = file ? fs.readFileSync(path.join(dir, file), "utf8").trim() : `License: ${pkg.license}`;
    return `${pkg.name} ${pkg.version} (${pkg.license})\n\n${text}\n`;
  });
  fs.writeFileSync(path.join(vendor, `${name}.LICENSE`), notices.join("\n" + "-".repeat(72) + "\n\n"));
  const size = fs.statSync(path.join(vendor, `${name}.js`)).size;
  console.log(`${name}.js: ${(size / 1024).toFixed(0)} KB, ${packages.size} packages`);
}
