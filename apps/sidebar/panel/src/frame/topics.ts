// THE HOME'S FIELDS THE SIDEBAR READS (home.watch's topics): frame/home.ts follows them, and the panel's head asks them
// as its script still loads (index.html: vite.config.ts writes them in) -- no import of anything, so the build's config
// reads it too.

/** The home's fields the list reads: its groups, their actors and apps' notifications; what the reader keeps of them
 * (hiding, titles, saved, folders and folders of groups, places, tasks, seen); the harnesses; the group each open app is
 * in and every open instance; the apps installed's version; where a new actor starts; whether the home is merged. */
export const TOPICS = [
  "merged",
  "gatherers",
  "hiding",
  "titles",
  "saved",
  "folders",
  "gatherer_folders",
  "places",
  "tasks",
  "seen",
  "harness_info",
  "harness_default",
  "harnesses",
  "app_groups",
  "instances",
  "apps_version",
  "cwd",
  "home_dir",
];
