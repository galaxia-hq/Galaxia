// The panes, their tasks and the work area (features/layout/): what the other features ask of them -- the panes and
// the actors open in them, the apps' panels and tabs above them, a minimized pane, where a new actor starts.

/** What the page shows (features/layout/shown.ts), as the system tier's layout.watch tells it: the screen's tabs, the
 * actors' panes and apps' panels in sight, whether the page is in front. Each item as the page keys it. */
export interface Shown {
  tabs: { id: string; title: string; here: boolean; items: { group: string; item: string }[] }[];
  shown: { group: string; item: string; focus: boolean }[];
  front: boolean;
  /** this page's own pane's actor, out of sight (`away`); the task of what is selected; a task of apps only shown; the
   * actors whose turn a pane's Chat saw opened before ag stored it */
  own: { group: string; item: string } | null;
  away: boolean;
  task: { group: string; item: string } | null;
  apps_only: { group: string; item: string } | null;
  opened: { group: string; item: string }[];
  /** the folders of `group` a change of groups followed last said to show open in the list, `n` counting such */
  open_folders: { group: string; folders: number[]; n: number } | null;
}

/** Where things start from a new tab (new-tab.ts's start place, step 35): a folder of the list (null: its top), and the
 * group picked where it is not the folder's ("self:" on its own). */
export interface StartPlace {
  folder?: number | null;
  group?: string;
}

/** The new tab the Launcher's frame draws for (the system tier's layout.new_tab: new-tab.ts's): its id (null: none in sight),
 * its draft, the keyboard given it, the actor the list has selected, whose keys, and where this browser starts things
 * (the place and harness kept: null, none). */
export interface NewTabShown {
  tab: string | null;
  draft: string;
  focus: number;
  selected: { group: string; channel: string } | null;
  desktop: boolean;
  start: { place: StartPlace | null; harness: string | null };
}
