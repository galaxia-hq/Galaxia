// THE PAGE DRAWN AGAIN AS THE HOME CHANGES -- what of it reads the home, now that the list of actors is the Sidebar's
// (its frame follows the home itself): the top bar's counts, the work area's blocks and the screen tabs' marks, a new
// tab's page (the Launcher's: told the actor selected), the settings panel's Manage groups and foot (the home it reads,
// the hook servers running) -- and what the page shows told again to the Sidebar (layout.watch).
import * as HG from "@galaxia/ui/home/groups";
import { layout } from "../../core/features";
import { CTX, isHidden } from "./home";
import { snap, state } from "./common";
import { refreshNewTab } from "./new-tab";
import { drawTotals } from "./Totals";
import { placeIfShown, workPlacer } from "./work-area";
import * as pageData from "../page/data";

/** The page's parts that read the home drawn again. */
export function homeDrawn(): void {
  const home = state.home;
  if (!home) return;
  pageData.drawn.agents = pageData.listSignature(); // what a home's draw compares with
  layout.shownChanged(); // (what the page shows, told again to the Sidebar's frame: layout.watch)
  const box = document.getElementById("top-totals");
  if (box) drawTotals(box, HG.totals(CTX as never, home.gatherers.filter((g) => !isHidden(g)) as never));
  placeIfShown(); // an actor or an app put in a task, or taken out: its block now
  if (workPlacer) workPlacer.tabs.draw(); // what each screen tab's actors do
  refreshNewTab(); // a new tab's page (the Launcher's) told the actor selected, as it is now
  const groups = document.getElementById("groups-cfg"); // (the settings panel's Manage groups: one database's alone)
  if (groups) groups.hidden = snap() || !(home as { merged?: boolean }).merged;
  const homeLine = document.getElementById("home"); // (the settings panel's foot: the home it reads)
  if (homeLine) homeLine.textContent = homeLine.title = (home as { home?: string }).home || "";
  const servers = (home as { hook_servers?: { port: number; upstream: string }[] }).hook_servers || [];
  const said = document.getElementById("servers");
  if (said)
    said.textContent = servers.length ? servers.map((s) => `:${s.port} → ${s.upstream}`).join("\n") : "None running.";
}
