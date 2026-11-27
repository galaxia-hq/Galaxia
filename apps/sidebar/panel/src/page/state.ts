// THE SIDEBAR'S STATE, as the list's modules read and write it (the page's core/page/state was theirs): the home it
// follows (home.watch: frame/home.ts), the actor the page's own pane shows (layout.watch's `own`), and the list's own --
// what is being named, a folder named in its line, the form for a new actor, what is starting.
import type { PageState } from "../list/link";

export const state: PageState = {
  home: null,
  selected: null,
  renaming: null,
  folderEdit: null,
  adding: null,
  starting: null,
};
