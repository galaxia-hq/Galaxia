// The page's own home (features/layout/seen.ts, home.ts): what the other features ask of it -- the home the stream sent
// taken, what the reader has seen, the actor a group opens on, the groups hidden, and the page's parts that read the
// home drawn again. (The list of actors is the Sidebar's, apps/sidebar, in its frame: it follows the home itself.)

/** An open app instance of a group, as the page has it. */
export interface GroupApp {
  app: { label?: string };
  name?: string;
  title?: string;
}

/** What a change of groups took (layout.follow's): the group it left and the one it went to, the actors and apps'
 * instances that moved, those closed for `to`'s own ({id: that one's}), the folders of `to` to show open. */
export interface GroupsChange {
  group?: string;
  to?: string;
  actors?: string[];
  apps?: string[];
  joined?: Record<string, string>;
  open?: number[];
}

/** The keys held as an item was clicked. */
export interface Keys {
  alt?: boolean;
  shift?: boolean;
  ctrl?: boolean;
  meta?: boolean;
}
