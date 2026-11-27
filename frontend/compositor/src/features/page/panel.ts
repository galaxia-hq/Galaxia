// The page's shell, as the old page's modules (the panes, the list) reach it through their links (app/links/: `panel`):
// its nodes by id, its stream opened again and taken, the reader's place kept in a pane's draw -- each the shell's own
// (core/features/shell.ts: features/page/stream.ts, place.ts), until those modules move.
import type { Pane } from "../../core/page/types";
import { shell } from "../../core/features";

/** The page's node with id `id`. */
export const $ = (id: string): HTMLElement => document.getElementById(id) as HTMLElement;
/** The page's stream opened, if it is not (the home alone: whatever the panes show). */
export const connect = (): void => shell.connect();
/** A message of the page's stream taken, in order. */
export const streamTake = (name: string, data: string, mine?: () => boolean): void =>
  shell.streamTake(name, data, mine);
/** `draw` run for pane `p` (the page's own, by default), the reader's place in it kept. */
export const keepingPlace = (draw: () => void, p?: Pane): void => shell.keepingPlace(draw, p);
