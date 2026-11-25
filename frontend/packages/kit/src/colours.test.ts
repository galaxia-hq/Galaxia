// Each of the dashboard's colours a panel's stylesheets read is one it is given (@galaxia/tokens' PANEL_COLOURS: kit.css's,
// and what the page hands it as its theme changes): one left out falls back to the panel's light value, and stays light
// in the dark theme.
import { DARK, declared, LIGHT, PANEL_COLOURS, PANEL_DARK } from "@galaxia/tokens";
import { readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { kitCss } from "../build.mjs";

const ROOT = path.resolve(import.meta.dirname, "../../../..");
const THEME = "frontend/packages/tokens/theme.css";
const read = (f: string) => readFileSync(path.join(ROOT, f), "utf8");
const names = (css: string, re: RegExp) => new Set([...css.matchAll(re)].map((m) => m[1]));
const list = (dir: string) => {
  try {
    return readdirSync(path.join(ROOT, dir));
  } catch {
    return [];
  }
};

// the panels here: the test apps' (tests/apps/), and the shared file editor's (Galaxia comes with no app: each is a
// repository of its own)
const PANELS = () => [
  ...list("tests/apps").map((app) => `tests/apps/${app}/panel`),
  "application_layer/app_kit/js/fileedit",
];

describe("the theme's colours given to the apps' panels", () => {
  it("include every one of the dashboard's a panel reads and does not set itself", () => {
    const dashboard = names(read(THEME), /(--[\w-]+)\s*:/g);
    const panels = PANELS();
    const missing: string[] = [];
    let sheets = 0;
    for (const dir of panels) {
      // a panel's stylesheets, loaded together: what one sets, the others read
      const css = list(dir)
        .filter((f) => f.endsWith(".css"))
        .map((f) => read(`${dir}/${f}`))
        .join("\n");
      if (!css) continue;
      sheets++;
      const own = names(css, /(--[\w-]+)\s*:/g);
      for (const v of names(css, /var\((--[\w-]+)/g))
        if (dashboard.has(v) && !own.has(v) && !PANEL_COLOURS.includes(v)) missing.push(`${dir}: ${v}`);
    }
    expect(sheets).toBeGreaterThan(0);
    expect(missing).toEqual([]);
  });
});

// The kit's colours (kit.css, as build.mjs makes it: linked before each panel's own stylesheets): each one given, light
// and dark, as the dashboard has it -- so a panel reads var(--ink) with no fallback, and is drawn right before the host's
// colours come.
describe("the kit's colours", () => {
  const base = read(THEME);
  const kit = kitCss();
  const light = declared(base, LIGHT),
    dark = declared(base, DARK);

  it("are the dashboard's, light and dark, every one the host gives a panel", () => {
    const kitLight = declared(kit, LIGHT),
      kitDark = declared(kit, PANEL_DARK);
    for (const v of PANEL_COLOURS) {
      expect(kitLight.get(v), v).toBe(light.get(v));
      expect(kitDark.get(v), v).toBe(dark.get(v)); // (one the dark theme leaves as it is: in neither)
    }
    expect([...kitLight.keys()].sort()).toEqual(PANEL_COLOURS.filter((v) => light.has(v)).sort());
  });

  it("leave no panel a fallback of its own for one of them", () => {
    const panels = PANELS();
    const own: string[] = [];
    for (const dir of panels)
      for (const f of list(dir).filter((f) => f.endsWith(".css")))
        for (const m of read(`${dir}/${f}`).matchAll(/var\((--[\w-]+)\s*,/g))
          if (PANEL_COLOURS.includes(m[1])) own.push(`${dir}/${f}: ${m[1]}`);
    expect(own).toEqual([]);
  });
});
