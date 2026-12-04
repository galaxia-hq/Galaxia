// Sandboxes' panel (apps/sandboxes; DESIGN.md, "Step 23", 23.6): connected first (the panel kit's `galaxia`,
// /_galaxia/galaxia.js: the overlay slot's instance, the home's own), then drawn. It follows, while it is in sight --
// the overlay laid out but out of sight asks nothing -- the home (home.watch: the groups, the list's tasks, the open
// windows and their machines) and its backend's `state` (the machines, its jobs: every POLL_MS, faster while one
// runs). A link opens it on a task (`task/<group>/<task>`: the task menu's command answers it) or on the machines.
import "@galaxia/tokens/theme.css";
import "./sandboxes.css";
import type { GalaxiaGlobal, JSONObject } from "@galaxia/kit/galaxia";
import type { GalaxiaFirstParty } from "@galaxia/kit/galaxia-system";
import { followHome, type HomeFollow } from "@galaxia/kit/home";
import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { TOPICS, placeKey, type PanelHome, type State } from "./model";
import { Sandboxes, type PanelHost } from "./Sandboxes";

declare global {
  interface Window {
    Galaxia?: GalaxiaGlobal;
  }
}

/** How often its backend's state is read while the panel is in sight; while a job runs. */
export const POLL_MS = 3000;
export const BUSY_MS = 800;

function App({ g }: { g: GalaxiaFirstParty }) {
  const [shown, setShown] = useState(false);
  const [state, setState] = useState<State | null>(null);
  const [home, setHome] = useState<PanelHome | null>(null);
  const [focus, setFocus] = useState<{ key: string; n: number } | null>(null);
  const [tick, setTick] = useState(0);

  // in sight or not: the overlay's box shown, or hidden (its frame then has no size)
  useEffect(() => {
    const io = new IntersectionObserver((es) => setShown(es.some((e) => e.isIntersecting)));
    io.observe(document.body);
    return () => io.disconnect();
  }, []);
  // a link: the panel on that task, or on the machines
  useEffect(() => {
    g.links.onOpen((form: string, values: JSONObject) => {
      setShown(true);
      if (form === "task/<group>/<task>")
        setFocus((f) => ({ key: placeKey(String(values.group), String(values.task)), n: (f?.n || 0) + 1 }));
    });
  }, [g]);
  // the home, followed while in sight
  useEffect(() => {
    if (!shown) return;
    let follow: HomeFollow<PanelHome> | null = null;
    follow = followHome<PanelHome>(g as never, TOPICS, (h) => setHome({ ...h }));
    return () => follow?.stop();
  }, [g, shown]);
  // its backend's state, read while in sight
  useEffect(() => {
    if (!shown) return;
    let gone = false,
      timer: ReturnType<typeof setTimeout> | undefined;
    const read = () =>
      g
        .request("state")
        .then((s) => {
          if (gone) return;
          setState(s as unknown as State);
          const busy = (s as unknown as State).jobs.some((j) => j.state === "running");
          timer = setTimeout(read, busy ? BUSY_MS : POLL_MS);
        })
        .catch(() => {
          if (!gone) timer = setTimeout(read, POLL_MS);
        });
    void read();
    return () => {
      gone = true;
      clearTimeout(timer);
    };
  }, [g, shown, tick]);

  const host: PanelHost = {
    request: (path, body) => g.request(path, body as JSONObject),
    close: () => void g.ui.close(),
  };
  return <Sandboxes host={host} state={state} home={home} focus={focus} refresh={() => setTick((t) => t + 1)} />;
}

async function boot(): Promise<void> {
  const g = (await window.Galaxia!.connect()) as unknown as GalaxiaFirstParty;
  g.ui.theme((t) => {
    if (t) document.documentElement.dataset.theme = String((t as { mode?: string }).mode || "dark");
  });
  createRoot(document.getElementById("app")!).render(<App g={g} />);
  document.body.dataset.ready = "1";
}

void boot().catch((e: unknown) => {
  const app = document.getElementById("app");
  if (app) app.textContent = `Sandboxes could not start: ${(e as Error).message || e}`;
  console.error(e);
});
