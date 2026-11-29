// MANAGE GROUPS' ENTRY: the settings panel's Groups row (shown in the home's one database only, not in a snapshot:
// home-drawn.ts), its button opening Groups (apps/groups: a first party app of the overlay slot) over the screen -- who
// shares context with whom, at a glance, and the switches, each change asked first.

import { openOverlay, warmOverlay } from "./slots";
import { paneNote } from "./heads";
import * as pageData from "../page/data";

/** Groups' app, as the overlay slot has it (its manifest's name). */
const GROUPS = "groups";

/** What this module does as the page starts: the button's press; Groups kept laid out while that button is in sight --
 * the settings panel open, its row shown -- so Manage groups draws in the page's first frame once pressed
 * (slots.ts's warmOverlay). */
export function start(): void {
  document.getElementById("manage-groups")?.addEventListener("click", () => {
    pageData.setAbout(false);
    if (!openOverlay(GROUPS)) paneNote("Manage groups isn't here yet: Groups has not started");
  });
  const about = document.getElementById("about"),
    row = document.getElementById("groups-cfg");
  if (about && row)
    new MutationObserver(() => warmOverlay(GROUPS, !about.hidden && !row.hidden)).observe(about, {
      attributes: true,
      attributeFilter: ["hidden"],
    });
}
