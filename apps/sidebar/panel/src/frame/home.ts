// THE HOME, as the Sidebar follows it: the system tier's home.watch of the fields the list reads (TOPICS), by
// @galaxia/kit/home's followHome -- the home whole first, then its changes made into it, each actor keyed; each home
// taken by the list (seen.ts's takeHome: what the reader has seen, its apps where the home has them now) and the list
// drawn from it.
import { followHome, type HomeFollow } from "@galaxia/kit/home";
import type { PageHome } from "../list/link";
import { galaxia } from "./features";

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

/** The home followed: fn(home) with each one made -> its follower (again, stop). */
export const followTheHome = (fn: (home: PageHome) => void): HomeFollow<PageHome> =>
  followHome<PageHome>(galaxia as never, TOPICS, fn);
