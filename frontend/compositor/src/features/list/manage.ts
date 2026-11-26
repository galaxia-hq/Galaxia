// ---- MANAGE GROUPS' ENTRY: the settings panel's Groups row, its button -- shown in the home's one database only (not
// in a snapshot) -- opening Groups (apps/groups: a first party app of the overlay slot), over the screen: who shares
// context with whom, at a glance, and the switches, each change asked first.
import { layout } from "../../core/features";
import { L, S, snap } from "./link";

/** Groups' app, as the overlay slot has it (its manifest's name). */
export const GROUPS = "groups";

export function manageEntry(): void {
  const n = document.getElementById("groups-cfg");
  if (n) n.hidden = snap() || !S().home!.merged;
}
// What this module did as the page's script ran, in that order: app/start.ts runs it once every module is loaded.
export function start(): void {
  document.getElementById("manage-groups")?.addEventListener("click", () => {
    L.data.setAbout(false);
    if (!layout.openOverlay(GROUPS)) layout.paneNote("Manage groups isn't here yet: Groups has not started");
  });
}
