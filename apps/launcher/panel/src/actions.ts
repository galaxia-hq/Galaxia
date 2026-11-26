// What the new-tab page does: ENTER starts a new actor where its line says (agents.create: in a group, or on its own,
// in the directory, on the harness), files it in the folder chosen (folders.file), has the page show it in this tab
// (layout.show: the new tab's page opening something, the page puts it in its tab), and sends it what was typed, its
// first message (agents.send) -- the tab's draft gone once it has started. Nothing is started till then: typing alone
// leaves no actor. An APP opens in this tab instead (apps.open, filed in the folder if it is a new one), or, one that
// opens with an agent of its own, starts with it (apps.start). Each kept as where the next new tab starts (where.ts).
// Why one could not be is said on the page, or, the tab showing it by then, over the page (notify.say).
import { noHarness, opensWithAgent, tooledOf, type Place } from "@galaxia/ui/start-rules";
import { galaxia } from "./galaxia";
import { useLauncher, type AppFound } from "./store";
import { cwdOf, groupOf, harnessOf, harnesses, keep, placeOf } from "./where";

const said = (e: unknown): string => String((e as Error)?.message || e);
const set = (part: Partial<ReturnType<typeof useLauncher.getState>>) => useLauncher.setState(part);

/** What is typed kept with the tab, as its draft. */
export function typed(text: string): void {
  set({ text, typed: true, ...(useLauncher.getState().error ? { error: "" } : {}) });
  void galaxia()
    .system.layout.setDraft(text)
    .catch(() => {});
}

/** Enter: a new actor where the line says, what was typed its first message, shown in this tab. */
export async function send(): Promise<void> {
  const s = useLauncher.getState(),
    text = s.text.trim();
  if (!text || s.busy || !s.home) return;
  const home = s.home,
    p = placeOf(s),
    g = groupOf(s, p),
    h = harnessOf(s),
    cwd = cwdOf(s, p).trim();
  if (!p || !g)
    return set({
      error: "Make a group first with the folder button at the top of the list.",
    });
  if (!h)
    return set({
      error: p.alone ? "No harness here can start an actor on its own. Pick a group under In." : noHarness(home),
    });
  if (!cwd) return set({ error: "Which directory? Choose one under Directory." });
  set({ busy: "Starting…", error: "" });
  const G = galaxia().system;
  let started: { session_id: string; gatherer: string };
  try {
    started = (await G.agents.create(g.name, {
      cwd,
      harness: h,
      ...(p.alone ? { alone: true } : {}),
    })) as {
      session_id: string;
      gatherer: string;
    };
  } catch (e) {
    return set({ busy: "", error: `Not started: ${said(e)}` });
  }
  const at = started.session_id;
  keep(home, { place: p, harness: h }, at);
  if (!p.alone && p.folder !== null) await G.folders.file([at], { folder: p.folder, group: g.name }).catch(() => {}); // (left at its group's top)
  set({ text: "" });
  await G.layout.setDraft("").catch(() => {});
  try {
    await G.layout.show(started.gatherer, at, { view: "files" });
  } catch (e) {
    void G.notify.say(`Started, but not shown: ${said(e)}`).catch(() => {});
  }
  set({ busy: "" });
  try {
    await G.agents.send(at, text, { group: started.gatherer });
  } catch (e) {
    void G.notify.say(`Not sent: ${said(e)}`).catch(() => {});
  }
}

/** One of the apps opened from the page -- in this tab, whatever is typed (what is typed stays with the tab) -- or why
 * not, said on it. */
async function running(what: string, run: () => Promise<void>): Promise<void> {
  if (useLauncher.getState().busy) return;
  set({ busy: `Opening ${what}…`, error: "" });
  try {
    await run();
  } catch (e) {
    set({ error: `${what}: ${said(e)}` });
  } finally {
    set({ busy: "" });
  }
}

/** An app opened in the place's group: a new one filed in the folder chosen (one open there already stays put), shown
 * as a click on its row shows it; one that opens with an agent of its own started with it, on the harness chosen (or
 * one that can give it its tools). */
export function openApp(app: AppFound): Promise<void> {
  return running(app.label, async () => {
    const s = useLauncher.getState(),
      home = s.home!,
      p = placeOf(s) as Place,
      g = groupOf(s, p)!,
      cwd = cwdOf(s, p);
    const folder = p.alone ? null : p.folder;
    const G = galaxia().system;
    const tooled = tooledOf(home, harnesses(s));
    if (opensWithAgent(app, tooled)) {
      const chosen = harnessOf(s);
      const h = chosen && tooled.includes(chosen) ? chosen : tooled[0];
      const got = (await G.apps.start(app.name, g.name, {
        ...(cwd ? { cwd } : {}),
        harness: h,
      })) as unknown as {
        instance: { id: string };
        session: { session_id: string; gatherer: string };
      };
      const at = got.session.session_id;
      keep(home, { place: p }); // (an app's own actor is no start of the home's: kept after the latest one)
      if (folder !== null) await G.folders.file([at], { folder, group: g.name }).catch(() => {});
      await G.layout.show(g.name, at, { view: "files" });
      await G.layout.show(g.name, `app:${got.instance.id}`).catch(() => {}); // (its panel above it)
      return;
    }
    const fresh = (id: string) => !useLauncher.getState().home?.instances?.[id];
    const inst = (await G.apps.open(app.name, g.name, cwd ? { folder: cwd } : {})) as unknown as { id: string };
    const item = `app:${inst.id}`,
      isNew = fresh(inst.id);
    keep(home, { place: p });
    if (isNew && folder !== null) await G.folders.file([item], { folder, group: g.name }).catch(() => {});
    await G.layout.show(g.name, item);
  });
}

/** "Apps…": the apps installed and to install, in their own place (a link to it, as any app's). */
export function manageApps(): void {
  void galaxia()
    .ui.link("ag://settings/apps")
    .catch((e: unknown) => set({ error: said(e) }));
}
