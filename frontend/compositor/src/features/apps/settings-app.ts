// SETTINGS, the first party app (apps/settings: ag's settings, the page's look, the app manager), as the page opens it
// -- from its logo's menu (Settings…, Manage apps), a new tab's "Apps…", a home with no model set, an agent's request to
// install an app come in -- in a tab of its own, at a place in it: a link to it (`ag://settings/<where>`: its manifest's
// [[links]]), handed to its panel as any app link is (features/layout/pane-links.ts's openAppLink). In the group it is
// open in, else where things start (the new-tab page's group), else the first. And what the page does as the apps
// installed change (appsChanged: the panels of those gone closed, the list drawn again), Settings installing or
// uninstalling one or not.
import { galaxia, layout, list, shell } from "../../core/features";
import { SNAPSHOT, panes } from "../../core/page/state";
import * as appHost from "./host";

/** The app's name. */
export const SETTINGS = "settings";

/** The group Settings opens in: the one it is open in, else where things start, else the first. */
function groupOf(): string {
  const open = panes.apps.find((p) => p.app.name === SETTINGS);
  if (open) return String(open.instance.gatherer || "");
  const p = layout.startPlace(),
    g = p && !p.alone ? layout.ntGroup(p) : null;
  return (g || layout.realGroups()[0])?.name || "";
}

/** Settings opened at `where` (one of its link forms: "general", "model", "apps", "apps/<name>", "request/<id>"): its
 * panel shown -- in a tab of its own, unless one shows it now -- and told where. Why it can't be, said over the panes. */
export async function openSettings(where = "general"): Promise<void> {
  if (SNAPSHOT) return;
  shell.setAbout(false);
  const app = appHost.named(SETTINGS);
  if (!app || app.failed)
    return layout.paneNote(`Settings ${app ? "failed to start" : "isn't loaded yet"}: reload the page.`);
  const g = groupOf();
  if (!g) return layout.paneNote("Settings opens in a group: start an actor first.");
  if (!panes.apps.some((p) => !p.held && p.app.name === SETTINGS)) await layout.openAppTab(g, SETTINGS, null);
  await layout.openAppLink(g, `ag://${SETTINGS}/${where}`).catch((e: Error) => layout.paneNote(e.message));
}

/** The apps installed read again: the panels of those gone closed (even held), the panes' buttons and the list drawn
 * again. */
export async function appsChanged(): Promise<void> {
  await appHost.load();
  for (const p of panes.apps.filter((q) => !appHost.named(q.app.name))) layout.appClosed(p.instance.id);
  layout.topChanged();
  list.renderAgents();
}

// An agent's request to install, update or uninstall an app (the home's app_requests): Settings opened at it, once
const asked = new Set<string>();
/** A home taken (the list's, features/list/seen.ts), its requests waiting: Settings opened at the first not handed to it
 * yet -- or, the page started with no model set, at the model's box, once the home has a group to open it in. */
export function homeCame(requests: readonly { id: string }[]): void {
  if (SNAPSHOT) return;
  const r = requests.find((x) => !asked.has(x.id));
  if (r) {
    asked.add(r.id);
    void openSettings(`request/${encodeURIComponent(r.id)}`);
  } else if (modelAsked === "waiting" && appHost.named(SETTINGS) && groupOf()) {
    modelAsked = "asked";
    void openSettings("model");
  }
}

// "No model set" -- in config.toml or for this dashboard (AG_LLM_MODEL): every Gatherer call fails until one is -- on the
// logo, read as the page starts and each time its menu opens or the page comes back in front (Settings, in a frame,
// may have set it); and, as the page starts with none, Settings opened at the model's box.
let modelAsked: "" | "waiting" | "asked" = "";
async function modelFlag(first = false): Promise<void> {
  let s: { llm?: { model?: string }; env?: Record<string, string> } | null;
  try {
    s = (await galaxia.system.config.read()) as typeof s;
  } catch {
    return;
  }
  if (!s) return; // (none read: nothing said)
  const unset = !(s.llm && s.llm.model) && !(s.env || {}).AG_LLM_MODEL;
  const flag = document.getElementById("cfg-flag");
  if (flag) flag.hidden = !unset;
  if (first && unset && !modelAsked) {
    modelAsked = "waiting";
    // now, if the page has its apps and a group; else as a home comes, or in a moment (20 s at most)
    const again = (n: number) => {
      homeCame([]);
      if (modelAsked === "waiting" && n > 0) setTimeout(() => again(n - 1), 500);
    };
    again(40);
  }
}

/** What this module did as the page's script ran, in that order: app/start.ts runs it once every module is loaded. */
export function start(): void {
  if (SNAPSHOT) return;
  for (const id of ["open-cfg", "apps-cfg"]) (document.getElementById(id) as HTMLElement).hidden = false;
  for (const [id, where] of [
    ["open-settings", "general"],
    ["manage-apps", "apps"],
  ] as const)
    document.getElementById(id)?.addEventListener("click", () => void openSettings(where));
  document.getElementById("about-btn")?.addEventListener("click", () => void modelFlag());
  window.addEventListener("focus", () => void modelFlag());
  void modelFlag(true); // (Settings opened, if need be, once the page has its apps and a group: homeCame)
}
