// The page's shell, as the old page's modules (the panes, the list) reach it through their links (app/links/: `panel`):
// its nodes by id, its stream opened again and taken, the reader's place kept in a pane's draw -- each the shell's own
// (core/features/shell.ts: features/page/stream.ts, place.ts), until those modules move.
import type { At, Pane } from "../../core/page/types";
import { shell } from "../../core/features";

/** The page's node with id `id`. */
export const $ = (id: string): HTMLElement => document.getElementById(id) as HTMLElement;
/** The page's stream opened again: for the actor of its own pane and the other panes'. */
export const connect = (): void => shell.connect();
/** A message of the page's stream taken, in order. */
export const streamTake = (name: string, data: string, mine?: () => boolean, sel?: At | null): void =>
  shell.streamTake(name, data, mine, sel);
/** `draw` run for pane `p` (the page's own, by default), the reader's place in it kept. */
export const keepingPlace = (draw: () => void, p?: Pane): void => shell.keepingPlace(draw, p);
