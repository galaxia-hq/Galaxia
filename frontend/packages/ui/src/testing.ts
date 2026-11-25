// For the renderers' tests (Vitest, in jsdom), here and in the page's: the vendored marked and DOMPurify as the page loads
// them, HTML read back as a reader sees it, and the harnesses' words.
import fs from "node:fs";
import path from "node:path";

/** The repository's root (this package is its frontend/packages/ui/). */
export const ROOT = path.resolve(import.meta.dirname, "../../../..");

/** Each harness as harness_kit describes it (the home's harness_info), as harness-info.json has it -- the words of its
 * reply blocks and of a turn stopped short, which test_dashboard_esc.py and test_dashboard_plan.py check are
 * harness_kit's. For the tests of what draws them, here and in the page. */
export const HARNESS_INFO = JSON.parse(
  fs.readFileSync(path.join(import.meta.dirname, "harness-info.json"), "utf8"),
) as Record<
  string,
  // (as much of the home's HarnessInfo as is read of it: its reply block, how its turns stop)
  { reply_block?: { open: string; close: string; title: string } | null; [more: string]: unknown }
>;

/** A vendored script (application_layer/dashboard/vendor/), run as the page runs it: what it makes. */
function vendored(file: string): unknown {
  const m = { exports: {} };
  new Function(
    "module",
    "exports",
    fs.readFileSync(path.join(ROOT, "application_layer", "dashboard", "vendor", file), "utf8"),
  )(m, m.exports);
  return m.exports;
}

/** window.marked and window.DOMPurify, as index.html's scripts set them before the page runs. */
export function loadVendored() {
  window.marked ??= vendored("marked.min.js") as Window["marked"];
  window.DOMPurify ??= vendored("purify.min.js") as Window["DOMPurify"];
}

const ENTITIES: Record<string, string> = { amp: "&", lt: "<", gt: ">", quot: '"', "#39": "'" };

/** HTML as its text: what the reader sees, less the tags. */
export const plain = (markup: string) =>
  markup
    .replaceAll("&#8203;", "")
    .replace(/<[^>]+>/g, "")
    .replace(/&(amp|lt|gt|quot|#39);/g, (_, e: string) => ENTITIES[e]);

/** [class, text] tokens as {class: [texts]}, plain text left out. */
export function tokens(pairs: [string, string][]) {
  const out: Record<string, string[]> = {};
  for (const [cls, t] of pairs) if (cls) (out[cls] ??= []).push(t);
  return out;
}
