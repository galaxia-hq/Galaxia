// The home, followed (the system tier's home.watch, its fields the new-tab page reads alone: TOPICS) by @galaxia/kit/home's
// followHome -- the home whole first, then each change made into it, the home whole again when they don't fit, opened
// again a second after it ends -- into the store. And the apps found (apps.list), read as the panel starts and each time
// a new tab comes in sight.
import { followHome as follow, type Watching } from "@galaxia/kit/home";
import { galaxia } from "./galaxia";
import { useLauncher, type AppFound, type LauncherHome } from "./store";

/** The home's fields the page reads: the groups and their actors, their folders, the reader's names for them, where a
 * new actor starts, the harnesses and the one a new agent starts on (step 25), the apps' open instances. */
export const TOPICS = [
  "gatherers",
  "nodes",
  "items",
  "merged",
  "cwd",
  "home_dir",
  "harnesses",
  "harness_info",
  "harness_default",
  "start_harness",
  "start_group",
  "instances",
  "machines",
  "launch_instances",
];
/** The home followed from now on, into the store -> what stops it. */
export function followHome(): () => void {
  const f = follow<LauncherHome>(galaxia() as unknown as Watching, TOPICS, (home) => useLauncher.setState({ home }));
  return () => f.stop();
}

/** The apps found read again (apps.list): those the reader opens -- none of Galaxia's own -- into the store. */
export async function readApps(): Promise<void> {
  try {
    const got = (await galaxia().system.apps.list()) as unknown as {
      apps?: AppFound[];
    };
    useLauncher.setState({
      apps: (got.apps || []).filter((a) => !a.first_party),
    });
  } catch {
    /* kept as they were */
  }
}
