// Settings' panel (apps/settings; DESIGN.md, "The end": Galaxia's first party apps, step H): connected first (the panel
// kit's `galaxia`, /_galaxia/galaxia.js: bound to its instance, Settings' one of its group), then drawn -- General
// shown, ag's settings read -- the page's theme followed (ui.theme), and the links to a place in it taken
// (galaxia.links.onOpen: links.ts).
import "./styles";
import { createRoot } from "react-dom/client";
import { setGalaxia, type PanelGalaxia } from "./galaxia";
import { opened } from "./links";
import { Settings, show, useShown } from "./Settings";

async function boot(): Promise<void> {
  const g = (await window.Galaxia!.connect()) as unknown as PanelGalaxia;
  setGalaxia(g);
  g.ui.theme((t) => {
    if (t) document.documentElement.dataset.theme = String((t as { mode?: string }).mode || "dark");
  });
  createRoot(document.getElementById("app")!).render(<Settings />);
  show("general");
  g.links.onOpen((form, values) => opened(form, values as Record<string, unknown>));
  // shown again (its tab come back to): what it shows read again -- an app installed elsewhere, config.toml edited
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") show(useShown.getState().part);
  });
}

void boot().catch((e: unknown) => {
  const app = document.getElementById("app");
  if (app) app.textContent = `Settings could not start: ${(e as Error).message || e}`;
  console.error(e);
});
