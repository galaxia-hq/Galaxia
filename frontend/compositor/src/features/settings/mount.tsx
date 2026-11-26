// ag's settings drawn into the dashboard's panel (frontend/compositor/index.html's #cfg), read once the page is up; and, with no
// model set, the panel opened at the model's box.
import { mountIn } from "../../core/ui/mounts";
import { AgSettings } from "./AgSettings";
import { Look } from "./Look";
import { unset, useSettings } from "./store";

export interface Panel {
  open: () => void;
  close: () => void;
}

/** The page's look, as Settings picks it, drawn into the panel's "This page" (a snapshot's too: the page answers it). */
export function mountLook(): void {
  const look = document.getElementById("look");
  if (look) mountIn(look).render(<Look />);
}

export function mountSettings(host: HTMLElement, panel: Panel) {
  host.hidden = false;
  mountIn(host).render(<AgSettings closePanel={panel.close} />);
  // "No model set" on the panel's button, in the page's header (still the old page's: features/page/data.js)
  const flag = document.getElementById("cfg-flag");
  useSettings.subscribe((st) => {
    if (flag) flag.hidden = !unset(st.settings);
  });
  useSettings
    .getState()
    .load()
    .then((s) => {
      if (!unset(s)) return;
      panel.open();
      setTimeout(() => document.getElementById("cfg-model-name")?.focus(), 0); // once drawn
    })
    .catch(() => {});
}
