// ---- MANAGE GROUPS' entry: the settings panel's Groups row, its button -- shown in the home's one database only (not
// in a snapshot). Manage groups itself is Groups' (features/groups/): who shares context with whom, at a glance, and the
// switches, each change asked first.
import { S, snap } from "./link";

export function manageEntry(): void {
  const n = document.getElementById("groups-cfg");
  if (n) n.hidden = snap() || !S().home!.merged;
}
