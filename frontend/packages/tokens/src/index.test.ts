// The theme's sheet and what is made of it, run in Node.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import {
  ANSI,
  ansiTheme,
  ansiVar,
  DARK,
  declared,
  LIGHT,
  PANEL_COLOURS,
  PANEL_DARK,
  panelCss,
  PANEL_VARS,
} from "./index.ts";

const THEME = readFileSync(new URL("../theme.css", import.meta.url), "utf8");
const light = declared(THEME, LIGHT),
  dark = declared(THEME, DARK);

describe("theme.css", () => {
  it("has a light value for every colour a panel is given, and a dark one for each its light one doesn't do for", () => {
    for (const n of PANEL_COLOURS) assert.ok(light.has(n), n);
    for (const n of ["--page", "--ink", "--term-ink", "--ansi-black", "--ansi-selection"]) assert.ok(dark.has(n), n);
    for (const n of dark.keys()) assert.ok(light.has(n) || n.startsWith("--buddy-"), `${n}: dark only`);
  });

  it("names a terminal's colours as xterm's theme does", () => {
    assert.equal(ansiVar("brightMagenta"), "--ansi-bright-magenta");
    assert.equal(ansiVar("selectionBackground"), "--ansi-selection");
    assert.equal(new Set(ANSI.map(ansiVar)).size, ANSI.length);
    assert.equal(PANEL_COLOURS.length, PANEL_VARS.length + ANSI.length);
  });
});

describe("panelCss: the panel kit's colours", () => {
  const kit = panelCss(THEME);
  const kitLight = declared(kit, LIGHT),
    kitDark = declared(kit, PANEL_DARK);

  it("are the page's, light and dark, every one a panel is given and no other", () => {
    assert.deepEqual([...kitLight.keys()], [...PANEL_COLOURS]);
    for (const n of PANEL_COLOURS) {
      assert.equal(kitLight.get(n), light.get(n), n);
      assert.equal(kitDark.get(n), dark.get(n), n); // (one the dark theme leaves as it is: in neither)
    }
    assert.match(kit, /^:root \{\n {2}color-scheme: light;/);
    assert.match(kit, /\n:root\[data-ag-theme="dark"\] \{\n {2}color-scheme: dark;/);
  });

  it("refuses a sheet without one of them", () => {
    assert.throws(() => panelCss(":root {\n  --ink: #000;\n}\n"), /no light value for --page/);
  });
});

describe("ansiTheme", () => {
  it("is xterm's theme from the colours as they are now", () => {
    const got = ansiTheme((n) => ` ${light.get(n) ?? ""} `);
    assert.equal(got.brightRed, "#a5293d");
    assert.equal(got.selectionBackground, "rgba(36,104,200,.20)");
    assert.equal(got.foreground, "#2b2a27");
    assert.equal(got.cursor, got.foreground);
    assert.equal(got.background, "var(--surface)"); // (a computed style's: the surface's colour)
  });
});
