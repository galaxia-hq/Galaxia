// The Sidebar's panel: the list of actors, or the rail, in the side slot (apps/sidebar; DESIGN.md, "The end", step 11).
// Connected first (the panel kit's `galaxia`, /_galaxia/galaxia.js: the side slot's instance, the home's own -- asked by
// the panel's head, index.html, with the home, as this script loads), the list's modules handed what they take of what
// is around them (frame/page.ts), then the home (the head's stream adopted), what the page shows, the apps found and what
// they add to rows followed, the list drawn as each comes; the page's theme and shape followed.
import "./styles";
import type { GalaxiaGlobal } from "@galaxia/kit/galaxia";
import type { GalaxiaFirstParty } from "@galaxia/kit/galaxia-system";
import type { EarlyWatch } from "@galaxia/kit/home";
import { startClocks } from "@galaxia/ui/clocks";
import { flushSync } from "react-dom";
import { createRoot } from "react-dom/client";
import { setAvatarOrigin } from "@galaxia/ui/stage/model";
import { onApps, readApps } from "./frame/apps";
import { contributions, followContributions, setGalaxia } from "./frame/features";
import { followTheHome } from "./frame/home";
import { framePage } from "./frame/page";
import { followedFolders, followShown, shown } from "./frame/shown";
import { setListPage } from "./list/link";
import { renderAgents, start as startList } from "./list/list";
import { start as startCarry } from "./list/carry";
import { start as startDrag } from "./list/drag";
import { start as startGathererFolders } from "./list/gatherer-folders";
import { openFollowed } from "./list/group-moves";
import { start as startModes } from "./list/modes";
import { loadRail } from "./list/modes-mount";
import { markSeen, start as startSeen, takeHome } from "./list/seen";
import { Mounts } from "./page/mounts";
import { state } from "./page/state";

declare global {
  interface Window {
    Galaxia?: GalaxiaGlobal;
    /** What the panel's head asked as this script loaded (index.html): its connection, and the home (once connected). */
    sidebarEarly?: { galaxia: Promise<unknown>; home: EarlyWatch | null };
    /** This page a popup's, in a snapshot's frame (src/snapshot.ts). */
    sidebarPopup?: boolean;
  }
}

// the panel's one React root: what the list draws into its nodes, each a portal of it (page/mounts.tsx)
const app = document.getElementById("app")!;
/** A popup's page (`?popup=1`; in a snapshot, the frame it says: src/snapshot.ts): the hover card or a menu, its own
 * chunk (popup/boot.ts) -- not the list's. */
const popupPage = new URLSearchParams(location.search).get("popup") === "1" || window.sidebarPopup === true;
if (!popupPage) flushSync(() => createRoot(app).render(<Mounts />));

async function boot(): Promise<void> {
  const early = window.sidebarEarly;
  const g = (await (early?.galaxia ?? window.Galaxia!.connect())) as unknown as GalaxiaFirstParty;
  setGalaxia(g);
  setAvatarOrigin((g as unknown as { origin?: string }).origin || "");
  g.ui.theme((t) => {
    if (t) document.documentElement.dataset.theme = String((t as { mode?: string }).mode || "dark");
  });
  const draw = () => {
    if (state.home) renderAgents();
  };
  let drawn = false;
  const home = followTheHome((h) => {
    try {
      takeHome(h);
      followedFolders(openFollowed);
      renderAgents();
    } catch (e) {
      console.error("the Sidebar's list:", e); // (what follows the home goes on: the next home draws it again)
    }
    if (!drawn) {
      drawn = true;
      setTimeout(() => void loadRail().catch(() => {}), 50); // (the first draw done)
    }
  }, early?.home);
  setListPage(framePage(draw, () => home.again()));
  startSeen();
  startList();
  startDrag();
  startCarry();
  startGathererFolders();
  startModes();
  startClocks();
  followShown(() => {
    state.selected = shown.own ? [shown.own.group, shown.own.item] : null;
    if (state.home) followedFolders(openFollowed); // (else once the home comes)
    markSeen();
    draw();
  });
  onApps(draw);
  void readApps();
  followContributions();
  contributions.onChange(draw);
}

void (
  popupPage
    ? import("./popup/boot").then((m) => m.bootPopup(window.sidebarEarly?.galaxia ?? window.Galaxia!.connect()))
    : boot()
).catch((e: unknown) => {
  document.body.textContent = `The Sidebar could not start: ${(e as Error).message || e}`;
  console.error(e);
});
