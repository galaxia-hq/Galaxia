// The home, followed (the system tier's home.watch: the home whole, then its changes, by its records), its fields the
// new-tab page reads alone (TOPICS); each change made into the home it has (@galaxia/protocol's applyHomePatch, as the
// page's stream makes them), the home whole again when they don't fit; opened again a second after it ends. And the
// apps found (apps.list), read as the panel starts and each time a new tab comes in sight.
import { applyHomePatch, type HomeChange } from "@galaxia/protocol";
import { galaxia } from "./galaxia";
import { useLauncher, type AppFound, type LauncherHome } from "./store";

/** The home's fields the page reads: the groups and their actors, their folders, the reader's names for them, where a
 * new actor starts, the harnesses, the apps' open instances. */
export const TOPICS = [
  "gatherers",
  "folders",
  "titles",
  "merged",
  "cwd",
  "home_dir",
  "harnesses",
  "harness_info",
  "instances",
];
const AGAIN_MS = 1000;

type Item = {
  home?: LauncherHome;
  v?: unknown;
  base?: unknown;
  changes?: HomeChange[];
};

/** The home followed from now on, into the store -> what stops it. */
export function followHome(): () => void {
  let stopped = false,
    v: unknown = null,
    stream: { close(): void } | null = null,
    timer: ReturnType<typeof setTimeout> | undefined;
  const open = () => {
    if (stopped) return;
    const s = galaxia().system.home.watch({ topics: TOPICS }, (raw) => {
      const it = raw as Item;
      if (it.home) {
        v = it.v ?? null;
        useLauncher.setState({ home: it.home });
        return;
      }
      const had = useLauncher.getState().home;
      if (!had || it.base !== v || !Array.isArray(it.changes)) return again(s); // (not of the home it has: whole again)
      try {
        useLauncher.setState({ home: applyHomePatch(had, it.changes) });
        v = it.v ?? null;
      } catch {
        again(s);
      }
    });
    stream = s;
    void s.done.then(() => {
      if (stream === s && !stopped) timer = setTimeout(open, AGAIN_MS); // (ended: followed again)
    });
  };
  // its changes not of the home it has: the stream let go of, and opened again -- the home whole first
  const again = (s: { close(): void }) => {
    if (stream !== s) return;
    stream = null;
    s.close();
    open();
  };
  open();
  return () => {
    stopped = true;
    clearTimeout(timer);
    stream?.close();
  };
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
