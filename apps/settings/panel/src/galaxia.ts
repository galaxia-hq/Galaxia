// The panel's `galaxia` (the panel kit's, /_galaxia/galaxia.js: `Galaxia.connect()`), a first party app's -- its
// system tier's calls among it (`galaxia.system`: config, manage_apps, notifications, organize, layout) -- held here
// for every part of the panel, filled once it has connected (main.tsx), or by a test with a fake's
// (@galaxia/kit/testing's FakeGalaxia: `setGalaxia`).
import type { GalaxiaGlobal } from "@galaxia/kit/galaxia";
import type { GalaxiaFirstParty } from "@galaxia/kit/galaxia-system";

declare global {
  interface Window {
    Galaxia?: GalaxiaGlobal;
  }
}

export type PanelGalaxia = GalaxiaFirstParty;

let held: PanelGalaxia | null = null;

/** The panel's `galaxia`, once it has connected. */
export function galaxia(): PanelGalaxia {
  if (!held) throw new Error("Settings: not connected to Galaxia yet");
  return held;
}

/** `g` the panel's `galaxia` from now on (main.tsx, as it connects; a test, a fake's). */
export function setGalaxia(g: PanelGalaxia): void {
  held = g;
}

/** The dashboard's own origin (the page around the panel: its `host`), what its marks are served from. */
export const HOST = new URLSearchParams(location.search).get("host") || "";
