// What the new-tab page does: ENTER starts a new actor where its line says (agents.create: in a group, or on its own,
// in the directory, on the harness), files it in the folder chosen (tree.move), sends it what was typed, its first
// message (agents.send), and has the page show it in this tab (layout.show: the new tab's page opening something, the
// page puts it in its tab) -- sent first, so Chat's first look at it has its turn opening, never its hello to a new
// actor -- the tab's draft gone once it has started. Nothing is started till then: typing alone leaves no actor. An APP
// opens in this tab instead (apps.open, filed in the folder if it is a new one), or, one that opens with an agent of
// its own, starts with it (apps.start). Each kept as where the next new tab starts (where.ts). Why one could not be is
// said on the page, or, the tab showing it by then, over the page (notify.say).
import { noHarness, opensWithAgent, tooledOf, usesAppAgentDefaults, type Place } from "@galaxia/ui/start-rules";
import { galaxia } from "./galaxia";
import { useLauncher, type AppFound } from "./store";
import { cwdOf, groupOf, groupOfStart, harnessOf, harnesses, keep, placeKept, placeOf } from "./where";
import { ALONE } from "@galaxia/ui/home/folder-groups";

const said = (e: unknown): string => String((e as Error)?.message || e);
/** How long Enter waits for a new actor's first message to be sent before it is shown anyway (a harness slow to take
 * it): long enough for a send's usual round trip, short enough that the click is seen to do something. */
export const SEND_WAIT_MS = 2000;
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
    text = s.text.trim(),
    tab = s.tab.tab;
  if (!text || !tab || s.busy || !s.home) return;
  const home = s.home,
    p = placeOf(s),
    g = groupOf(s, p),
    h = harnessOf(s),
    cwd = cwdOf(s, p).trim();
  // (step 35) the group it starts in: the one picked under Group, else the place's -- its folder's setting, the start
  // group at the top -- filed where the place is whatever group it is in
  const into = p ? groupOfStart(s, p) : null,
    alone = into === ALONE;
  if (!p || !g)
    return set({
      error: alone
        ? "Pick a group under Group: none to run an actor on its own under."
        : "Make a group first in Manage groups.",
    });
  if (!h)
    return set({
      error: alone ? "No harness here can start an actor on its own. Pick a group under Group." : noHarness(home),
    });
  if (!cwd) return set({ error: "Which directory? Choose one under Directory." });
  set({ busy: "Starting…", error: "" });
  const G = galaxia().system;
  let started: { session_id: string; gatherer: string };
  try {
    started = (await G.agents.create(g.name, {
      cwd,
      harness: h,
      ...(alone ? { alone: true } : {}),
    })) as {
      session_id: string;
      gatherer: string;
    };
  } catch (e) {
    const error = `Not started: ${said(e)}`;
    if (useLauncher.getState().tab.tab === tab) set({ busy: "", error });
    else {
      set({ busy: "" });
      void G.notify.say(error).catch(() => {});
    }
    return;
  }
  const at = started.session_id;
  keep({ place: placeKept(s, p) });
  if (p.folder !== null)
    await G.tree.move(`folder:${p.folder}`, { items: [at], group: started.gatherer }).catch(() => {}); // (else at the top)
  // (sent before it is shown: Chat draws it from its first look as the turn it opens -- else, for a moment, its hello to
  // an actor with no message yet; shown whatever comes of it, once sent, refused, or SEND_WAIT_MS gone by, its message
  // still on its way)
  const sending: Promise<unknown> = G.agents.send(at, text, { group: started.gatherer }).then(
    () => null,
    (e: unknown) => e ?? new Error("not sent"),
  );
  const slow = Symbol("slow");
  let timer: ReturnType<typeof setTimeout> | undefined;
  const first = await Promise.race([sending, new Promise((r) => (timer = setTimeout(() => r(slow), SEND_WAIT_MS)))]);
  clearTimeout(timer);
  try {
    await G.layout.show(started.gatherer, at, { view: "files", tab });
  } catch (e) {
    void G.notify.say(`Started, but not shown: ${said(e)}`).catch(() => {});
  }
  useLauncher.setState((current) => ({
    busy: "",
    ...(current.tab.tab === tab ? { text: "" } : {}),
  }));
  const unsent = first === slow ? await sending : first;
  if (unsent) void G.notify.say(`Not sent: ${said(unsent)}`).catch(() => {});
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
export function openApp(app: AppFound, location?: { machine: string; folder: string }): Promise<void> {
  return running(app.label, async () => {
    const s = useLauncher.getState(),
      home = s.home!,
      p = placeOf(s) as Place,
      g = groupOf(s, p)!,
      cwd = cwdOf(s, p);
    const folder = p.folder;
    const G = galaxia().system;
    const tooled = tooledOf(home, harnesses(s));
    if (opensWithAgent(app, tooled)) {
      const chosen = harnessOf(s);
      const h = chosen && tooled.includes(chosen) ? chosen : tooled[0];
      const useAppDefaults = usesAppAgentDefaults(app.name);
      const directory = useAppDefaults ? s.cwd?.trim() : cwd;
      const got = (await G.apps.start(app.name, g.name, {
        ...(directory ? { cwd: directory } : {}),
        harness: h,
      })) as unknown as {
        instance: { id: string };
        session: { session_id: string; gatherer: string };
      };
      const at = got.session.session_id;
      keep({ place: placeKept(s, p) });
      if (!useAppDefaults && folder !== null)
        await G.tree.move(`folder:${folder}`, { items: [at], group: g.name }).catch(() => {});
      await G.layout.show(g.name, at, { view: "files" });
      await G.layout.show(g.name, `app:${got.instance.id}`).catch(() => {}); // (its panel above it)
      return;
    }
    const fresh = (id: string) => !useLauncher.getState().home?.instances?.[id];
    const inst = (await G.apps.open(app.name, g.name, location ?? (cwd ? { folder: cwd } : {}))) as unknown as {
      id: string;
    };
    const item = `app:${inst.id}`,
      isNew = fresh(inst.id);
    keep({ place: placeKept(s, p) });
    if (isNew && folder !== null)
      await G.tree.move(`folder:${folder}`, { items: [item], group: g.name }).catch(() => {});
    await G.layout.show(g.name, item);
  });
}

/** "Apps…": the apps installed and to install, in their own place (a link to it, as any app's). */
export function manageApps(): void {
  void galaxia()
    .ui.link("ag://settings/apps")
    .catch((e: unknown) => set({ error: said(e) }));
}
