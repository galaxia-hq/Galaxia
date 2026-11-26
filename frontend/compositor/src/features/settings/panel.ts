// ------------------------------------------------------------------ ag's settings ag's config.toml (settings.py):
// drawn by AgSettings.tsx (mount.tsx) at the top of the dashboard's panel, on a live page; what it calls of the page,
// through the page's shell (core/features/shell.ts): the panel opened or closed. The page's stream and its place kept
// in a pane's draw are the page's shell's (features/page/stream.ts, place.ts); the old page's modules that import them
// from here (the panes, the list) reach them so till they move.
import type { At, Pane } from "../../core/page/types";
import { SNAPSHOT } from "../../core/page/state";
import { shell } from "../../core/features";
import { mountLook, mountSettings } from "./mount";

/** The page's node with id `id`. */
export const $ = (id: string): HTMLElement => document.getElementById(id) as HTMLElement;
/** The page's stream opened again: for the actor of its own pane and the other panes'. */
export const connect = (): void => shell.connect();
/** A message of the page's stream taken, in order. */
export const streamTake = (name: string, data: string, mine?: () => boolean, sel?: At | null): void =>
  shell.streamTake(name, data, mine, sel);
/** `draw` run for pane `p` (the page's own, by default), the reader's place in it kept. */
export const keepingPlace = (draw: () => void, p?: Pane): void => shell.keepingPlace(draw, p);

/** ag's own settings drawn into the panel's `#cfg` -- not in a snapshot, which has none: app/start.ts calls it once
 * every module has started. */
export function mountAgSettings(): void {
  mountLook();
  const cfg = document.getElementById("cfg");
  if (cfg && !SNAPSHOT) mountSettings(cfg, { open: () => shell.setAbout(true), close: () => shell.setAbout(false) });
}
