// THE PAGE'S OWN PARTS' STATE (zustand), as the App draws them (app/Live.tsx, app/About.tsx): the logo's menu open or
// not, the page's state said in it (and on the logo's title), the picks it shows -- Chat's earlier turns, the
// notifications' choices -- Pause or Resume, which of its rows show, the home it reads and the hook servers running,
// and "No model set" by the logo; and what its buttons do, each set by the module whose it is as the page starts
// (features/layout/page-look.ts, page-start.ts, manage.ts, home-drawn.ts; features/apps/settings-app.ts;
// features/notify/page.ts). The App draws it.
import { create } from "zustand";

/** What the logo's menu's buttons do: each set by the module whose it is, as the page starts. */
export interface ChromeActs {
  /** its ×: closed */
  close: () => void;
  /** Chat's earlier turns picked */
  earlier: (pick: "messages" | "whole") => void;
  /** a notifications' choice picked: actors too or apps only, on this computer too or in the platform only */
  heed: (what: "actors" | "system", on: boolean) => void;
  /** Pause, or Resume */
  pause: () => void;
  /** Open Settings (`general`), Manage apps (`apps`) */
  settings: (where: "general" | "apps") => void;
  /** Manage groups */
  groups: () => void;
}

export interface ChromeState {
  /** the logo's menu open */
  about: boolean;
  /** the page's state, said: "Live · updated …", "Paused", "Connecting…", "Not updated: …" ("": nothing said yet) */
  live: string;
  /** Chat's earlier turns, as this browser last picked them */
  earlier: "messages" | "whole";
  /** the notifications' choices (none: not drawn yet) */
  heed: { actors: boolean; system: boolean } | null;
  /** live updates paused (its button says Resume) */
  paused: boolean;
  /** a page kept as it was (a snapshot): no Pause */
  snapshot: boolean;
  /** Settings' rows shown (Open Settings, Manage apps): not in a snapshot */
  settings: boolean;
  /** Manage groups' row shown: the home's one database, not in a snapshot */
  groups: boolean;
  /** "No model set", by the logo */
  noModel: boolean;
  /** the home the page reads, at the menu's foot */
  homePath: string;
  /** the hook servers running, said ("": not read yet) */
  servers: string;
  acts: Partial<ChromeActs>;
}

export const useChrome = create<ChromeState>()(() => ({
  about: false,
  live: "",
  earlier: "messages",
  heed: null,
  paused: false,
  snapshot: false,
  settings: false,
  groups: false,
  noModel: false,
  homePath: "",
  servers: "",
  acts: {},
}));

/** What a module's buttons in the logo's menu do, set. */
export const chromeActs = (acts: Partial<ChromeActs>): void =>
  useChrome.setState((s) => ({ acts: { ...s.acts, ...acts } }));

/** What the page's state dot shows for `live`: green while live, amber paused, red on an error. */
export const liveState = (live: string): string =>
  /^Live/.test(live) ? "live" : live === "Paused" ? "paused" : /^Not /.test(live) ? "error" : "";
