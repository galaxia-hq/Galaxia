// CONTRIBUTIONS (protocol 1.4; the interface's README, "Contributions"): what the apps add to the shared screen without
// a panel -- followed as they change (store.ts), drawn at the compositor's own points (the top bar's status: top.ts; the
// command palette: palette.ts) and handed to the features that draw theirs (core/features/contributions.ts: the list's
// actor rows, the layout's tabs and panels' frames). A command picked runs in its app's own process, given only what it
// was picked on (points.ts).
import "./contributions.css";
import { startPalette } from "./palette";
import { follow, onChange } from "./store";
import { drawStatus } from "./top";

/** What this module does as the page starts (app/start.ts): followed, the bar drawn as it changes, the palette's key. */
export function start(): void {
  startPalette();
  onChange(() => drawStatus());
  drawStatus();
  follow();
}
