// What the Sidebar's panel hands its popups' page (the manifest's [panel] popups: "card", "menu", "start"; popup/), and what the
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
 * `depth`, a small line (`small`: the item before it another way); a separator; `data`, attributes of its button (an
 * app's command: its app and name). */
export interface ItemWire {
  sep?: boolean;
  html?: string;
  text?: string;
  note?: string | null;
  depth?: number;
  small?: boolean;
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

/** A start box, drawn (popup/start.tsx): what it is (`title`; `alone`, the list head's box for an actor on its own, its
 * note under its title), its directory box (what it is called and holds to start with, `dir`), the folders a click away
 * under it (`picks`, and what they are called), a button for each harness (its value, its name, its badge as the panel
 * drew it) and the one Enter starts, what it asks when no directory is typed, and why the last try failed. */
export interface StartBoxWire {
  title: string;
  alone: boolean;
  label: string;
  placeholder: string;
  dir: string;
  picks: string[];
  picksLabel: string;
  runOn: string;
  hs: { value: string; name: string; html: string }[];
  enter: string;
  ask: string;
  error: string;
}
/** The panel's word to a start box shown: starting (`busy`), or why it did not start. */
export interface StartBoxTold {
  busy: boolean;
  error: string;
}
/** What the reader did in a start box: a harness chosen (Enter: the box's own), the directory typed. */
export type StartBoxSaid = { go: { harness: string; dir: string } };
/** (step 25.3) The picker of where an agent's executor runs, in the start box's popup: its machines, This Mac first --
 * each its name as said, what is wrong with reaching it ("" none), the folder offered there, whether its executor is
 * there now -- the one picked first, and why the panel's last try failed. */
export interface ExecutorBoxWire {
  kind: "executor";
  title: string;
  machines: { name: string; label: string; trouble: string; folder: string; now: boolean }[];
  machine: string;
  /** its executor's folder now, on the machine it is on */
  folder: string;
  error: string;
}
/** What the reader did in the picker: a machine and a folder there, moved to. */
export type ExecutorBoxSaid = { move: { machine: string; folder: string } };
/** The keys held at a press, as layout.show takes them. */
export interface Keys {
  alt: boolean;
  shift: boolean;
  ctrl: boolean;
  meta: boolean;
}
