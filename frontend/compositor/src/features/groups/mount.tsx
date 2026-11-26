// Groups drawn in the page: a box of its own at the body's end, a mount of the page's one React root (core/ui/mounts).
import { mountIn } from "../../core/ui/mounts";
import { Groups } from "./Manage";

let box: HTMLElement | null = null;
/** Groups drawn, once: what it draws drawn again by its own store as that and the home change. */
export function drawGroups(): void {
  if (box) return;
  box = Object.assign(document.createElement("div"), { className: "groups-root" });
  document.body.append(box);
  mountIn(box).render(<Groups />);
}
