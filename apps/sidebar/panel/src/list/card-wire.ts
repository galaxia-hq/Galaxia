// What the Sidebar's panel hands its popups' page (the manifest's [panel] popups: "card", "menu"; popup/), and what the
// reader's doing there hands back -- over the port the two frames share, their messages structured clones: no function,
// no node, a group by its name, an actor by its channel. Types alone: imported by both sides, drawing nothing.
import type { CardEdit, StartInfo } from "./CardParts";
import type { TabAt } from "./rows";
import type { AppItem, AppManifest, ListHome } from "./types";

/** Which card shows, as CardParts.tsx's CardWhat has it -- each thing by its id in the card's group. */
export type WhatWire =
  | { kind: "actor"; a: string; shown: boolean }
  | { kind: "task"; t: number }
  | { kind: "app"; o: string }
  | { kind: "folder"; f: number; live: boolean; opened: number[]; asking: boolean; here: boolean }
  | { kind: "gatherer"; here: boolean; folded: boolean };

/** An item of a menu, drawn: its mark (else its icon) as the panel built it, what it says, a note under it, set in by
 * `depth`; a separator; `data`, attributes of its button (an app's command: its app and name). */
export interface ItemWire {
  sep?: boolean;
  html?: string;
  text?: string;
  note?: string | null;
  depth?: number;
  data?: Record<string, string>;
}
/** A menu, drawn: its heading (`title`, said over it; `sub`, a second line under it) and its items. */
export interface MenuWire {
  head: string;
  title?: string | null;
  sub?: string | null;
  items: ItemWire[];
}

/** The card's page handed what it draws now: the home as the card reads it (its group's alone), which card, its name
 * box, whether it is one to use (`live`) and what a screen reader calls it; what the list's derivations read besides
 * the home (when the reader looked at each item, the actors a pane saw open a turn, the group's apps, the apps found);
 * and what the card asks the panel, answered here as it is now (the card's queries: the tab its item is open in, who
 * named the actor, what "+" adds, the start buttons, the question a folder's × asks). */
export interface CardWire {
  home: ListHome;
  g: string;
  what: WhatWire;
  edit: CardEdit | null;
  live: boolean;
  label: string | null;
  snapshot: boolean;
  besideKey: string;
  seenAt: Record<string, number>;
  opened: string[];
  apps: AppItem[];
  found: AppManifest[];
  tabs: Record<string, TabAt | null>;
  nameNote: string;
  adds: { key: string; title: string } | null;
  addMenu: { where: string; items: ItemWire[] } | null;
  start: { new: StartInfo | null; more: StartInfo | null };
  closeAsk: { said: string; where: string } | null;
}

/** What the reader did in the card: something pressed (`act`, the card's host call of that name, its arguments by id);
 * the pointer on it or off it, the focus in it or out, a menu of it open or shut. */
export type CardSaid = { act: string; args: unknown[] } | { hover: boolean } | { focus: boolean } | { menu: boolean };
/** What the reader did in a menu: an item chosen (its index). */
export type MenuSaid = { chose: number };
/** The keys held at a press, as layout.show takes them. */
export interface Keys {
  alt: boolean;
  shift: boolean;
  ctrl: boolean;
  meta: boolean;
}
