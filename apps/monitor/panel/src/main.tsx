// Monitor's panel: every actor's latest turn, full screen, in the overlay slot (apps/monitor; DESIGN.md, "The end",
// step 8). Connected (the panel kit's `galaxia`, /_galaxia/galaxia.js: its instance the overlay's, in the first
// group), the avatars taken from the platform's origin, the clocks started (each card's "3m ago", a turn's time so
// far), then the Monitor at work (app.tsx).
import "@galaxia/ui/old-keys"; // first: the keys this browser kept under the old name moved, before any is read
import "./styles";
import type { GalaxiaGlobal } from "@galaxia/kit/galaxia";
import type { GalaxiaFirstParty } from "@galaxia/kit/galaxia-system";
import { startClocks } from "@galaxia/ui/clocks";
import { setAvatarOrigin } from "@galaxia/ui/stage/model";
import { MonitorApp } from "./app";

declare global {
  interface Window {
    Galaxia?: GalaxiaGlobal;
  }
}

async function boot(): Promise<void> {
  const galaxia = (await window.Galaxia!.connect()) as unknown as GalaxiaFirstParty;
  setAvatarOrigin(galaxia.origin || "");
  startClocks();
  new MonitorApp(galaxia, document.getElementById("monitor")!).start();
}

void boot();
