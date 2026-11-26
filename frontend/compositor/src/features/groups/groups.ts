// GROUPS (DESIGN.md, "The end": Groups, a first party app of the overlay slot -- here, step 10's first part, ported in
// the page onto Galaxia's calls): Manage groups -- who shares context with whom, each group's folders and actors with
// their switches, rows dragged as the list's -- and the question each change of groups asks first. It reaches the
// server only through its host's `galaxia` calls (ask.ts: groups.*, folders.*), reads the home and the page through its
// host (host.ts), and draws itself (Manage.tsx) into a box of its own.
import "./groups.css";
import { readFolded, setOpen } from "./store";

let started = false;
/** Groups' start, once its host is given: what the user folded read, then Groups drawn (`draw`) -- drawn again as its
 * host's home changes (Manage.tsx). */
export function startGroups(draw: () => void): void {
  if (started) return;
  started = true;
  readFolded();
  draw();
}
/** Manage groups opened, or closed. */
export const openGroups = (): void => setOpen(true);
export const closeGroups = (): void => setOpen(false);
