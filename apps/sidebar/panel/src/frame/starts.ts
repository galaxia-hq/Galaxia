// THE START PIECES, in the Sidebar's frame (the page's were features/layout/starts.ts, StartBoxes.tsx and new-form.ts,
// for its own list): what a group's or a folder's "+" holds -- a new agent, on the harness its line picks and (34b) the
// Galaxia instances its "…" form picks to run, and run its commands, on (list/AgentLine.tsx), then the apps -- the hover card's "+ actor" and "+ ⋯", the list head's "+" for an
// actor on its own, the list's form for a new actor under its group's row, and what starts each (agents.create -- with
// the instances picked: its run, and its own executor, there from its start --, apps.start, apps.open). Worked out from the
// home by @galaxia/ui/start-rules, as the Launcher's are: the harnesses that run here, the directory a group's new actor
// starts in (its latest active actor's), the apps offered and which open with an agent of their own, the folders a box
// offers a click away. What is started is shown as a click on its row shows it (layout.show: in a tab of its own, its
// message box given the keys), and where it started kept as this browser's start pick (layout.set_start: the page's,
// kept for every start box of it -- a new tab's Launcher starts from it too). A box that asks first (a directory, an
// app's folder) is a popup of the Sidebar's (list/start-popup.ts); a menu one of its own (list/menu-popup.ts) -- one at
// a time, so a box opened from a menu's item takes the menu's place. From the hover card (its page's press), each hangs
// where the card did, the card gone as it opens.
import { tildePath } from "@galaxia/ui/highlight";
import { createArgs, whereOf, whereWords, type StartWhere } from "./start-where";
import {
  APP_START,
  byLabel,
  everyActor,
  folderPicks,
  foldersOf,
  noHarness as noHarnessIn,
  opensWithAgent,
  startCwd,
  startable as startableIn,
  tooledOf as tooledIn,
  type StartGroup,
} from "@galaxia/ui/start-rules";
import { aimStart, fileStarted, folderById, startIn } from "../list/folders";
import { ALONE_NEW } from "../list/Head";
import type { MenuInfo, MenuItem, StartMenu } from "../list/host";
import { L, snap } from "../list/link";
import { collapsed, renderAgents, titleOf } from "../list/list";
import { appInfo, readApps } from "../list/apps";
import { buttonOf, focusBack, htmlOf, menuWire, openMenu, type HungFrom } from "../list/menu-popup";
import { listMode, setListMode } from "../list/modes";
import { closeBox, openBox, popOpen, rowPop } from "../list/start-popup";
import { selectApp } from "../list/task-acts";
import type { AppManifest, Folder, Gatherer } from "../list/types";
import type { AgentPicked, ExecutorBoxSaid, StartBoxSaid, StartBoxWire } from "../list/card-wire";
import { el } from "../page/dom";
import { harnessBadge, harnessName } from "../page/harness";
import { ICONS, strokeIcon } from "../page/icons";
import { state } from "../page/state";
import { agentItems, choices, crewItems, nextFace, pickedOr } from "./agent-line";
import { inGroupLine } from "./start-in-group";
import { folderOn, machinePicks, onMachine, onWords, type AppOpening } from "./app-machines";
import { appMarkImg, appNamed, appsFound } from "./apps";
import { galaxia } from "./features";
import { appsOnlyKey } from "./shown";

export { agentItems, crewItems, nextFace, rowPop };

/** The form for a new actor under a group's row (state.adding): its group, the directory, the harness, where it runs
 * and runs its commands (34b; none: this home), why not. */
interface Adding {
  gatherer: string;
  cwd?: string;
  harness?: string;
  /** (34b) where it runs, and where its commands run (StartWhere's) */
  machine?: string;
  commands?: string;
  error?: string;
}
/** A box a start asks first: what it draws, and what a harness chosen starts (thrown: why not, said in it). */
interface StartBox {
  wire: StartBoxWire;
  go(harness: string, dir: string): Promise<unknown>;
}
/** What a start button opens: a menu, or a box. */
type PopWhat = { menu: MenuInfo } | { box: StartBox };

const said = (e: unknown): string => String((e as Error)?.message || e);
const say = (text: string) => void galaxia.system.notify.say(text).catch(() => {});
const sys = () => galaxia.system;
const home = () => state.home as unknown as Parameters<typeof startableIn>[0];
const homeDir = () => state.home?.home_dir;
const icon = (name: string, size: number) => strokeIcon(ICONS[name] || name, size);

/** The harnesses a new actor can run on here: the one a new agent starts on first (start-rules' `defaultHarness`). */
export const startable = (): string[] => startableIn(home());
export const noHarness = (): string => noHarnessIn(home());
/** The harnesses that can give an app's agent its tools. */
const tooledOf = (hs: string[]): string[] => tooledIn(home(), hs);
/** The apps offered (each once, by its label) -- not Galaxia's own. */
const openableApps = (): AppManifest[] =>
  (snap() ? [] : appsFound()).filter((a) => !a.failed && !a.first_party).sort(byLabel);
const where = (g: Gatherer): string | null => {
  const cwd = startCwd(g);
  return cwd ? tildePath(cwd, homeDir()) : null;
};

// ---------------------------------------------------------------- what is open: a menu or a box, by its button's key

let menuShut: (() => void) | null = null;
/** What is open of the start pieces, closed. */
export function closePop(): void {
  closeBox();
  menuShut?.();
  popOpen("", null);
}
/** `what` hung from `at` (a button of the list's, or the card's place), by its button's key. The same menu's button
 * pressed again: closed. */
export function openPop(key: string, at: HungFrom, what: PopWhat): void {
  const again = rowPop.key === key && "menu" in what;
  closePop();
  if (again) return;
  if ("box" in what) {
    const box = what.box;
    const go = (s: StartBoxSaid | ExecutorBoxSaid) =>
      "go" in s ? box.go(String(s.go.harness), String(s.go.dir).trim()) : Promise.resolve();
    openBox(key, at, box.wire, go, (why) => say(`Not started: ${why}`));
    return;
  }
  const m = what.menu,
    button = buttonOf(at);
  popOpen(key, button);
  const shut = openMenu(
    at,
    menuWire(m, icon),
    (i, picked) => {
      const it = m.items[i];
      if (it && !it.sep) it.run(button || document.body, picked);
    },
    (why) => {
      if (menuShut === shut) menuShut = null;
      if (rowPop.key === key) popOpen("", null);
      if (why === "esc") focusBack(button);
    },
  );
  menuShut = shut;
}
/** The button of what is open. */
export const popButton = (): HTMLElement | null => rowPop.el;

// ---------------------------------------------------------------- starting

/** Where something started in group `gname` is kept as started in: in the folder aimed at (the list's startIn) or
 * `folder`, else its top; on its own. */
function placeOf(gname: string, alone: boolean, folder?: number | null): Record<string, unknown> {
  if (alone) return { alone: true };
  const fid =
    folder !== undefined ? folder : startIn.g === gname && folderById(gname, startIn.folder) ? startIn.folder : null;
  return { g: gname, folder: fid };
}
/** This browser's start pick set (the page's: layout.set_start). */
const keep = (pick: { place?: Record<string, unknown>; harness?: string }) =>
  void sys()
    .layout.setStart(pick)
    .catch(() => {});
/** `item` shown as a click on its row shows it (`beside`: as a ⌘-click), on `view`; an actor's message box given the
 * keys (`focus`). */
const shown = (group: string, item: string, opts: { beside?: boolean; view?: string; focus?: boolean } = {}) =>
  sys().layout.show(group, item, {
    keys: { alt: false, shift: false, ctrl: false, meta: !!opts.beside },
    ...(opts.view ? { view: opts.view } : {}),
    ...(opts.focus ? { focus: true } : {}),
  });

/** The new actor shown, its message box ready: its agent starts with its first message. Listed before it is shown.
 * `join`, for one added to a task (the list's addToTask): what puts it there, once started -- and it shown beside the
 * actor it was added to. `alone`: an actor on its own from its start, run under `gatherer` (the list head's "+").
 * `where` (34b, start-where.ts): the instance it runs on (a full client: its run there, at its folder's last part under
 * the home there) and the one its commands run on (its own executor's, step 25), where not there -- the platform
 * refusing, nothing started. Where it
 * started kept as this browser's start pick, but for one added to a task. -> the session. */
export async function startSession(
  gatherer: string,
  cwd: string,
  harness: string,
  join: ((s: { session_id: string }) => Promise<void>) | null = null,
  alone = false,
  where: StartWhere = {},
): Promise<{ session_id: string; gatherer: string }> {
  state.starting = { gatherer: alone ? ALONE_NEW : gatherer, harness };
  renderAgents();
  let s: { session_id: string; gatherer: string };
  try {
    const opts = { cwd, harness, ...(alone ? { alone: true } : {}), ...createArgs(where, cwd) };
    s = (await sys().agents.create(gatherer, opts)) as unknown as { session_id: string; gatherer: string };
    if (!join) keep({ place: placeOf(gatherer, alone) }); // (its harness not kept: a new one starts on the default)
    if (join) await join(s);
    else if (!alone) await fileStarted(gatherer, s.session_id);
    state.adding = null;
    collapsed.delete(s.gatherer);
    void L.data.loadHome(); // (the home whole again: the new actor in it, as the server has it now)
    try {
      await shown(s.gatherer, s.session_id, {
        beside: !!join && !!state.selected && !appsOnlyKey(), // (added to a task: beside the one it joins)
        view: "files",
        focus: true,
      });
    } catch (e) {
      say(`Started, but not shown: ${said(e)}`);
    }
  } finally {
    state.starting = null;
    renderAgents();
  }
  return s;
}
/** One of an app with an agent of its own started (apps.start): its actor listed and shown, its panel above.
 * `opening.machine`: the machine the app runs on (step 27.3; its agent runs here, in `cwd`). `opening.alone` (step 31,
 * provisional): both on their own -- the actor run under `gatherer`, the app in its group of one. */
async function startWithApp(
  gatherer: string,
  cwd: string | null,
  name: string,
  harness: string,
  opening: AppOpening = {},
): Promise<void> {
  state.starting = { gatherer: opening.alone ? ALONE_NEW : gatherer, harness: `${APP_START}${name}:${harness}` };
  renderAgents();
  try {
    const got = (await sys().apps.start(name, gatherer, {
      ...(cwd ? { cwd } : {}),
      harness,
      ...onMachine(opening),
      ...(opening.alone ? { alone: true } : {}),
    })) as unknown as {
      instance: { id: string };
      session: { session_id: string; gatherer: string };
    };
    keep({ place: placeOf(gatherer, !!opening.alone) });
    const at = got.session.session_id,
      g = opening.alone ? got.session.gatherer : gatherer; // (on its own: its group of one)
    if (!opening.alone) await fileStarted(gatherer, at);
    state.adding = null;
    collapsed.delete(g);
    if (opening.alone) await L.data.loadHome(); // (its group of one listed before it is shown)
    try {
      await shown(g, at, { view: "files" });
      await shown(g, `app:${got.instance.id}`); // (its panel above it)
    } catch (e) {
      say(`Started, but not shown: ${said(e)}`);
    }
  } finally {
    state.starting = null;
    renderAgents();
  }
}
/** An app opened in group `gname` at `folder`: shown as a click on its row shows it. `opening.alone` (step 31,
 * provisional): a new one on its own, in a group of one of its own (`self:app:<its id>`), listed before it is shown. */
async function openAppTab(gname: string, name: string, folder: string | null, opening: AppOpening = {}): Promise<void> {
  const app = appNamed(name);
  if (!app || snap()) return;
  const at = folderOn(folder, opening, app),
    alone = !!opening.alone;
  let inst: { id: string; gatherer: string };
  try {
    inst = (await sys().apps.open(name, gname, {
      ...(at ? { folder: at } : {}),
      ...onMachine(opening),
      ...(alone ? { alone: true } : {}),
    })) as unknown as { id: string; gatherer: string };
  } catch (e) {
    say(`${app.label}: ${said(e)}`);
    return;
  }
  const g = alone ? inst.gatherer : gname;
  if (alone) await L.data.loadHome();
  await readApps(g, true);
  const o = appInfo(g, inst.id);
  if (o) await selectApp(g, o, {} as never);
  else await shown(g, `app:${inst.id}`).catch((e: unknown) => say(`${app.label}: ${said(e)}`));
}

/** A new actor in `g` on `harness` (where it runs and runs its commands: `where`) in its latest directory -- or, with
 * none (or starting there failed), the list's form for it, in sight, asking. */
async function addSession(g: Gatherer, harness: string, where: StartWhere = {}): Promise<unknown> {
  const cwd = startCwd(g);
  if (harness && cwd) {
    try {
      return await startSession(g.name, cwd, harness, null, false, where);
    } catch (e) {
      state.adding = { gatherer: g.name, cwd, harness, ...whereOf(where), error: said(e) } satisfies Adding;
    }
  } else state.adding = { gatherer: g.name, cwd, harness, ...whereOf(where) } satisfies Adding;
  if (listMode === "folded") setListMode("list"); // its form is the list's: in sight
  renderAgents();
  focusBack(document.querySelector<HTMLInputElement>(".newform input")); // (the keys asked of the page for it)
}

// ---------------------------------------------------------------- the "+" menu, the card's buttons

/** What "+ ⋯" offers: each app by its name and mark -- "…" where it opens a box first (its own agent's harness, its
 * folder), hung from `at` (else the button its menu hung from). `alone` (the list head's "+", step 31, provisional):
 * each on its own -- an app's agent an actor on its own run under `g`, the app in its group of one; one with no agent
 * in a group of one of its own, at the latest active actor's directory. */
function moreStarts(g: Gatherer, hs: string[], key: string, at: HungFrom | null = null, alone = false): MenuItem[] {
  const tooled = tooledOf(hs);
  const cwd = alone ? startCwd(everyActor(home()!)) : startCwd(g);
  return openableApps().map((a): MenuItem => ({
    icon: "app",
    mark: a.mark ? appMarkImg(a) : null,
    ...(opensWithAgent(a, tooled)
      ? {
          text: `${a.label}…`,
          ...machinePicks(a),
          run: (button: HTMLElement, picked?: AgentPicked) =>
            openPop(key, at || button, appStartBox(g, tooled, a, { machine: picked?.machine, alone })),
        }
      : {
          text: a.label,
          ...machinePicks(a),
          run: (_b: HTMLElement, picked?: AgentPicked) =>
            void openAppTab(g.name, a.name, cwd, { machine: picked?.machine, alone }),
        }),
  }));
}
/** The list head's "+"'s apps (group-moves.ts's aloneMenu): each on its own (`moreStarts`'s `alone`), what it starts
 * run under `g`, its box hung from the head's "+". */
export const aloneStarts = (g: Gatherer, hs: string[]): MenuItem[] => moreStarts(g, hs, ALONE_NEW, null, true);

/** What the list's "+" holds (a group's row's, or a folder's line's, `folder`: what it starts goes in it): everything
 * that can start there, in one menu -- a new agent (its harness and machine picked on its line), the coordinator
 * agent's line while it has none open (crewItems), then the apps -- headed by where (the folder, else the group) and
 * its directory. With nothing to start, its title says why. (Step 35) `over` "all": the list head's, its coordinator
 * agent's line the one over everything; each agent line's "…" its group, the place's to begin with. */
export function startMenu(g: Gatherer, folder: Folder | null = null, over: "all" | null = null): StartMenu {
  const hs = startable(),
    dir = where(g);
  const fid = folder ? folder.id : null,
    place = folder ? folder.name : g.name,
    at = folder ? `:${fid}` : "";
  const ours = !!state.starting && state.starting.gatherer === g.name;
  const starting = ours && startIn.g === g.name && startIn.folder === fid ? String(state.starting!.harness) : "";
  const key = `start:${g.name}${at}`;
  const items: MenuItem[] = [
    ...agentItems(hs, null, nextFace(g)).map((x) =>
      inGroupLine(x, g, folder, (p) => addSession(g, p.harness, whereOf(p))),
    ),
    ...crewItems(over ? null : g, over ?? (folder ? `folder:${fid}` : `group:${g.name}`), hs),
    ...(hs.length ? [{ sep: true, text: "", run: () => {} }] : []),
    ...moreStarts(g, hs, key),
  ];
  const busy = hs.includes(starting) || starting.startsWith(APP_START);
  if (!items.some((it) => !it.sep))
    return { key, busy: false, off: true, title: noHarness(), label: noHarness(), head: "", items: [] };
  return {
    key,
    busy,
    off: !!state.starting,
    title: `New in ${place}${dir ? ` · ${dir}` : ""}`,
    label: `New in ${place}`,
    head: `New in ${place}`,
    sub: dir,
    items,
  };
}

// The "+ actor" and "+ ⋯" of a group's or a folder's hover card (the list's CardFolder; `f` null: the group's top): what
// each says (cardStart), and what a press does (cardStartPress): "+ actor", a new actor there -- on the one harness at
// once, or on the one picked from a drop-down -- in the directory of its group's latest active actor; with none (or
// starting there failed), a box asks for the directory first. "+ ⋯": the "+" menu's apps.
const railKey = (g: Gatherer, f: Folder | null = null) => `rail:${g.name}${f ? `:${f.id}` : ""}`;
const railMoreKey = (g: Gatherer, f: Folder | null = null) => `railmore:${g.name}${f ? `:${f.id}` : ""}`;
export function cardStart(which: "new" | "more", g: Gatherer, f: Folder | null = null) {
  const hs = startable(),
    place = f ? f.name : titleOf(g),
    off = !!state.starting;
  if (which === "more") {
    const key = railMoreKey(g, f),
      others = moreStarts(g, hs, key);
    if (!others.length) return null;
    return {
      key,
      disabled: off,
      busy: false,
      label: `More to start in ${place}`,
      haspopup: "menu",
      expanded: rowPop.key === key,
      title: `More to start in ${place}: ${others.map((o) => o.text.replace("…", "").toLowerCase()).join(", ")}`,
    };
  }
  if (!hs.length)
    return {
      key: null,
      disabled: true,
      busy: false,
      title: noHarness(),
      label: noHarness(),
      haspopup: null,
      expanded: null,
    };
  const key = railKey(g, f),
    cwd = startCwd(g),
    dir = where(g);
  const busy =
    !!state.starting &&
    state.starting.gatherer === g.name &&
    startIn.folder === (f ? f.id : null) &&
    hs.includes(String(state.starting.harness));
  const pops = choices(hs) || !cwd;
  return {
    key,
    disabled: off,
    busy,
    label: `New actor in ${place}`,
    title: `New actor in ${place}${dir ? ` · ${dir}` : ""} · ${hs.map((h) => harnessName(h)).join(" or ")}`,
    haspopup: pops ? (cwd ? "menu" : "dialog") : null,
    expanded: pops ? rowPop.key === key : null,
  };
}
export function cardStartPress(which: "new" | "more", g: Gatherer, f: Folder | null, at: HungFrom): void {
  const hs = startable(),
    place = f ? f.name : titleOf(g),
    dir = where(g) || "";
  if (which === "more") {
    aimStart(g.name, f ? f.id : null);
    const key = railMoreKey(g, f);
    openPop(key, at, { menu: { head: `New in ${place}`, items: moreStarts(g, hs, key, at), title: dir, sub: dir } });
    return;
  }
  const key = railKey(g, f),
    cwd = startCwd(g);
  if (rowPop.key === key) return closePop();
  aimStart(g.name, f ? f.id : null);
  if (!cwd) openPop(key, at, railNewBox(g, hs));
  else if (choices(hs))
    openPop(key, at, {
      menu: {
        head: `New actor in ${f ? place : titleOf(g)}`,
        items: agentItems(hs, null, nextFace(g)).map(({ h, ...it }) => ({
          ...it,
          run: (_b: HTMLElement, picked?: AgentPicked) => {
            const p = pickedOr(h, picked);
            void railStart(g, p.harness, key, at, whereOf(p));
          },
        })),
        title: dir,
        sub: dir,
      },
    });
  else void railStart(g, hs[0], key, at);
}
/** A new actor of `g` on `harness` (where it runs and runs its commands: `where`), from a card's "+ actor": starting it
 * failing, the box asks for the directory, hung where the card's button was (the card's place; its button, if it is
 * still there). */
async function railStart(
  g: Gatherer,
  harness: string,
  key: string,
  at: HungFrom,
  where: StartWhere = {},
): Promise<void> {
  const cwd = startCwd(g);
  try {
    await startSession(g.name, cwd, harness, null, false, where);
  } catch (e) {
    const button = buttonOf(at);
    if (button && !button.isConnected) say(`Not started: ${said(e)}`);
    else openPop(key, at, railNewBox(g, startable(), harness, cwd, said(e), false, where));
  }
}

// ---------------------------------------------------------------- the boxes

/** The harnesses' buttons of a box. */
const harnessButtons = (hs: string[]) =>
  hs.map((h) => ({ value: h, name: harnessName(h), html: htmlOf(harnessBadge(h)) }));

/** The box for a new actor of `g`: the directory it works in (the one tried, `cwd`, if starting there failed -- why:
 * `error`; else the platform's own), the folders its actors work in a click away, a button for each harness, Enter
 * starting `harness`. `alone`: the list head's, for an actor on its own run under `g` -- the folders any actor works in.
 * `where`: where the one started runs and runs its commands (the "+" line's picks that failed; none: this home). */
export function railNewBox(
  g: Gatherer | null,
  hs: string[],
  harness = hs[0],
  cwd = "",
  error = "",
  alone = false,
  where: StartWhere = {},
): { box: StartBox } {
  const dir = tildePath(cwd || state.home?.cwd || "", homeDir());
  const of = alone || !g ? everyActor(home()!) : (g as unknown as StartGroup);
  return {
    box: {
      wire: {
        title: (alone || !g ? "New actor on its own" : `New actor in ${titleOf(g)}`) + whereWords(where),
        alone,
        label: "Working directory",
        placeholder: "~/projects/my-project",
        dir,
        picks: folderPicks(foldersOf(of, homeDir()), dir),
        picksLabel: alone ? "Where actors work" : "Where its actors work",
        runOn: "Run on",
        hs: harnessButtons(hs),
        enter: harness,
        ask: "Which directory?",
        error,
      },
      go: (h, at) => startSession(g?.name || "", at, h, null, alone, where),
    },
  };
}
/** The box for a new one of an app with an agent of its own (and its actor) in a folder of the reader's choice: its
 * group's current one to start with, the folders its actors work in a click away, a button for each harness its agent
 * can run on. `opening.alone` (the list head's, step 31, provisional): both on their own, the actor run under `g` --
 * the latest active actor's folder to start with, the folders any actor works in a click away. */
function appStartBox(g: Gatherer, hs: string[], app: AppManifest, opening: AppOpening = {}): { box: StartBox } {
  const alone = !!opening.alone;
  const of = alone ? everyActor(home()!) : (g as unknown as StartGroup);
  const cwd = startCwd(of),
    dir = cwd ? tildePath(cwd, homeDir()) : "";
  return {
    box: {
      wire: {
        title: `New ${app.label}${alone ? " on its own" : ""}${onWords(opening)}`,
        alone,
        label: "Folder",
        placeholder: "~/writing/my-paper",
        dir,
        picks: folderPicks(foldersOf(of, homeDir()), dir),
        picksLabel: alone ? "Where actors work" : "Where its actors work",
        runOn: "Run its agent on",
        hs: harnessButtons(hs),
        enter: hs[0],
        ask: "Which folder?",
        error: "",
      },
      go: (h, at) => startWithApp(g.name, at, app.name, h, opening),
    },
  };
}

// The list's FORM FOR A NEW ACTOR, under its group's row (state.adding: the list asks for it, Boxes.tsx's NewForm, and
// puts it in whole), opened by the "+" menu's Agent line: the directory, a button for each harness, and why it did not
// start -- no app, each one the menu's own line, opening its own box. Enter starts the harness last chosen (the
// primary), not the first of the buttons; with none chosen, no harness is marked, and Enter waits for a click.
export function newForm(): HTMLFormElement {
  const adding = state.adding as Adding,
    fixed = adding.gatherer,
    hs = startable();
  const off = state.starting ? { disabled: "" } : {};
  const cwd = el("input", {
    name: "cwd",
    value: adding.cwd || state.home?.cwd || "",
    spellcheck: "false",
  }) as HTMLInputElement;
  const err = el("div", { class: "err", role: "alert", text: adding.error || (hs.length ? "" : noHarness()) });
  const starts = hs.map((h) =>
    el(
      "button",
      { type: "submit", value: h, class: h === adding.harness ? "primary" : "", ...off },
      harnessBadge(h),
      harnessName(h),
    ),
  );
  const form = el(
    "form",
    { class: "newform", "aria-label": "New session" },
    el("div", {
      class: "desc",
      text: `New actor in ${fixed}` + whereWords(adding),
    }),
    el("label", {}, "Working directory", cwd),
    err,
    el(
      "div",
      { class: "row" },
      el(
        "button",
        {
          type: "button",
          onclick: () => {
            state.adding = null;
            renderAgents();
          },
        },
        "Cancel",
      ),
      ...starts,
    ),
  ) as HTMLFormElement;
  cwd.addEventListener("keydown", (ev) => {
    if (ev.key !== "Enter") return;
    ev.preventDefault();
    const chosen = starts.find((b) => b.classList.contains("primary"));
    if (chosen) form.requestSubmit(chosen);
  });
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const submitter = (ev as SubmitEvent).submitter as HTMLButtonElement | null;
    const harness = submitter ? submitter.value : adding.harness || "";
    Object.assign(adding, { cwd: cwd.value.trim(), harness, error: "" });
    try {
      await startSession(fixed, adding.cwd || "", harness, null, false, whereOf(adding));
    } catch (e) {
      adding.error = said(e);
      renderAgents();
    }
  });
  return form;
}
