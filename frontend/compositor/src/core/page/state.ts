// The page's state, which its modules share, read and set as `state.<field>`: the home it draws from, whether live
// updates are paused, its follow of the home -- the home's store's (core/store/home.ts) -- and the actor of its own pane,
// the layout's store's (core/store/layout.ts). The panes' and panels' parts and frames: the frame host's (core/ui/
// FrameHost.tsx), their records ./frames.ts's.
import { useHome } from "../store/home";
import { useLayout } from "../store/layout";
import type { PageFields, PageState, Snapshot } from "./types";

/** A snapshot's data (index.html), or none. */
export const SNAPSHOT: Snapshot | null = (window as unknown as { AG_SNAPSHOT?: Snapshot | null }).AG_SNAPSHOT ?? null;
/** The server pushes each change (home.watch); this is only how often the "ago" texts are redrawn. */
export const AGO_MS = 30000;
/** How many actors' panes fit side by side: the page's own and the others beside it. */
export const MAX_PANES = 4;

const field = <K extends keyof PageFields>(k: K, get: () => PageFields, set: (v: Partial<PageFields>) => void) => ({
  get: (): PageFields[K] => get()[k],
  set: (v: PageFields[K]) => set({ [k]: v }),
  enumerable: true,
});
const home = () => useHome.getState() as unknown as PageFields,
  toHome = (v: Partial<PageFields>) => useHome.setState(v as never);
const lay = () => useLayout.getState() as unknown as PageFields,
  toLay = (v: Partial<PageFields>) => useLayout.setState(v as never);

/** The page's state: each of its fields its store's. */
export const state = Object.defineProperties({} as PageState, {
  home: field("home", home, toHome),
  selected: field("selected", lay, toLay),
  paused: field("paused", home, toHome),
  stream: field("stream", home, toHome),
});
