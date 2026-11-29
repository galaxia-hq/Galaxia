// THE PAGE'S OWN PARTS' STATE (zustand), as the App draws them (app/Chrome.tsx): the logo's menu open or not, the
// page's state said in it (and on the logo's title), the picks it shows -- Chat's earlier turns, the notifications'
// choices. The page's modules set it (features/layout/page-look.ts, page-data.ts; features/notify/page.ts); the App
// draws it.
import { create } from "zustand";

export interface ChromeState {
  /** the logo's menu open */
  about: boolean;
  /** the page's state, said: "Live · updated …", "Paused", "Connecting…", "Not updated: …" ("": nothing said yet) */
  live: string;
  /** Chat's earlier turns, as this browser last picked them */
  earlier: "messages" | "whole";
  /** the notifications' choices (none: not drawn yet) */
  heed: { actors: boolean; system: boolean } | null;
}

export const useChrome = create<ChromeState>()(() => ({ about: false, live: "", earlier: "messages", heed: null }));

/** What the page's state dot shows for `live`: green while live, amber paused, red on an error. */
export const liveState = (live: string): string =>
  /^Live/.test(live) ? "live" : live === "Paused" ? "paused" : /^Not /.test(live) ? "error" : "";
