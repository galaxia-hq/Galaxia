// WHAT THE PAGE TELLS THE PANEL, followed: the agent pane it draws (the system tier's ui.pane: its agent, the view picked
// for it, whether it can be minimized now), every group's actors (ui.all_actors: whom a message between actors names),
// the theme (ui.theme: its mode, colours and how an actor at work is drawn), the panel's mode (ui.mode: whole, or
// minimized to its own small form), and Chat's own setting (settings.get: how its earlier turns start). Each kept in
// `frameState`; a change handed to what draws with it (`told`).
import { galaxia } from "../core/features";
import type { PageGatherer, PageHome } from "../core/page/types";
import { harnessesOf } from "../chat/data";

/** The agent pane as the page has it (ui.pane's item). */
export interface PaneSaid {
  group: string | null;
  channel: string | null;
  view: string | null;
  minimizable: boolean;
  /** the page's own pane with no other beside it: its head names no one */
  alone?: boolean;
  /** the pane in focus */
  focused?: boolean;
  /** an app's panel open above the panes: the head in Chat's files bar */
  top?: boolean;
  /** the apps of the task its actor is in (what contributes to its menu says of them: `attached`) */
  apps?: string[];
  /** the page at a phone's width: its narrow layout (the pane's too) */
  narrow?: boolean;
}
/** Every group's actors (ui.all_actors' item). */
interface AllActors {
  gatherers: { name: string; agents: Record<string, unknown>[] }[];
  harnesses?: unknown[];
  home_dir?: string;
  cwd?: string;
}
interface ThemeSaid {
  mode: "light" | "dark";
  vars?: Record<string, string>;
  avatar?: string;
}

/** What the frame has of the page around it, as last told. */
export const frameState = {
  /** ui.pane has said which agent (or none) */
  told: false,
  pane: null as PaneSaid | null,
  /** the view picked here and told the page (ui.set_view), till the page tells it back: its own word on the view */
  viewAsked: null as string | null,
  minimizable: false,
  /** "whole", or "compact": minimized, its own small form shown */
  mode: "whole",
  actors: null as AllActors | null,
  /** the look: how an actor at work is drawn */
  avatar: "acting",
  /** Chat's earlier turns: "messages" or "whole" (its setting) */
  earlier: "messages",
  /** what the terminals' view reads of the home: whether the dashboard runs terminals here */
  terminals: true as boolean | undefined,
  /** the home as the pane's parts read it: the harnesses' facts (Chat's stream's) and every group's actors */
  home(): PageHome | null {
    const h = harnessesOf();
    const gatherers = (this.actors?.gatherers || []) as unknown as PageGatherer[];
    return {
      gatherers,
      harness_info: h ? h.harness_info : {},
      harness_default: h ? h.harness_default : "",
      terminals: this.terminals,
      home_dir: this.actors?.home_dir,
      cwd: this.actors?.cwd,
    } as unknown as PageHome;
  },
};

/** What follows a change: the pane given another agent or view, the theme, the mode, the actors, the setting. */
export interface Told {
  pane(now: PaneSaid | null, was: PaneSaid | null): void;
  theme(t: ThemeSaid): void;
  mode(mode: string): void;
  actors(): void;
  earlier(): void;
}

/** Each followed, from now: what is now first, then each change. */
export function follow(told: Told): void {
  galaxia.system.ui.pane((item) => {
    const was = frameState.pane,
      now = (item as unknown as PaneSaid | null) || null;
    frameState.told = true;
    frameState.pane = now;
    frameState.minimizable = !!now?.minimizable;
    told.pane(now, was);
  });
  galaxia.system.ui.allActors((item) => {
    frameState.actors = (item as unknown as AllActors | null) || null;
    told.actors();
  });
  galaxia.system.ui.theme((item) => {
    const t = item as unknown as ThemeSaid;
    if (!t) return;
    document.documentElement.dataset.theme = t.mode;
    frameState.avatar = t.avatar === "simple" ? "simple" : "acting";
    told.theme(t);
  });
  galaxia.ui.mode((mode) => {
    frameState.mode = String(mode || "whole");
    told.mode(frameState.mode);
  });
  const earlier = (s: Record<string, unknown>) => {
    frameState.earlier = s.earlier_turns === "whole" ? "whole" : "messages";
    told.earlier();
  };
  galaxia.settings.get().then(earlier, () => {});
  galaxia.settings.onChange((s) => earlier(s as Record<string, unknown>));
}
