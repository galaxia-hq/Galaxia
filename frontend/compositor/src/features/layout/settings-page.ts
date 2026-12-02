// SETTINGS' PAGE: Settings (apps/settings, the first party app), the home's own -- its instance in no group (the server's
// app_host.py HOME), so a home with no group has it -- shown in a tab of its own as a page of the platform's
// (tabs.ts's openPage("settings"), named after it: tab-look.ts's PAGES), its panel's frame in the work area's box for a
// tab showing nothing. The frame is made as Settings is first opened -- made in that box at once (the frame host's),
// hidden, so it loads while its tab is drawn -- and kept there, hidden while another tab shows, never moved (`keepIn`:
// what else the box draws is put beside it); its × closes Settings' tab. A link to a place in it (`ag://settings/<where>`) is handed to
// its panel as any app link is.
//
// Ahead of a first open, as the logo's menu opens (`settingsAhead`, features/apps/settings-app.ts): its instance opened
// -- no frame made -- so the open itself asks the server nothing.
import { frameHooks } from "./app-hooks";
import { snap } from "./common";
import { workPlacer } from "./work-area";
import type { AppFrame, Instance } from "./types";
import * as appHost from "../apps/host";
import * as appLinks from "../apps/links";
import { newPanel } from "./common";

export const SETTINGS = "settings";
let pane: AppFrame | null = null;
let ahead: Promise<Instance | null> | null = null;
let making: Promise<AppFrame> | null = null;

/** Settings' instance, the home's own: opened once (the server keeps it, as it keeps any). */
export function settingsAhead(): Promise<Instance | null> {
  if (!ahead && !snap() && appHost.named(SETTINGS))
    ahead = appHost.open(SETTINGS, "", null).catch(() => {
      ahead = null; // (asked again at the next open)
      return null;
    });
  return ahead || Promise.resolve(null);
}

/** Its panel's frame, made once. */
function frame(): Promise<AppFrame> {
  if (pane) return Promise.resolve(pane);
  making ||= (async () => {
    const app = appHost.named(SETTINGS);
    if (!app || app.failed)
      throw new Error(`Settings ${app ? "failed to start" : "isn't loaded yet"}: reload the page.`);
    const inst = await settingsAhead();
    if (!inst) throw new Error("Settings couldn't be opened: reload the page.");
    if (!workPlacer) throw new Error("Settings: the work area isn't placed yet: reload the page.");
    // made in the box for a tab showing nothing, hidden -- its frame loading at once, as its tab is drawn -- and kept
    // there (the frame host's)
    const p = newPanel(app, inst, { ...frameHooks(), close: () => void closeSettings() }, workPlacer.empty, {
      className: "settings-pane",
      hidden: true,
    });
    pane = p;
    return p;
  })().finally(() => (making = null));
  return making;
}

/** Settings shown -- its tab, else a tab of its own -- and handed `href` (a link to a place in it). */
export async function showSettings(href: string): Promise<void> {
  if (snap() || !workPlacer) return;
  const p = await frame();
  await workPlacer.tabs.openPage(SETTINGS); // (its box drawn: drawSettingsPage)
  const app = appHost.named(SETTINGS)!;
  const h = appLinks.parseHref(href),
    m = h && appLinks.matchPath(app.links, h.path);
  if (h && m) p.intent("link", { href: h.href, path: h.path, part: h.part, values: m.values, form: m.form });
  p.frame.focus();
}

/** The box of a tab showing nothing, drawn as Settings' page (the tab's page is "settings"): its frame shown there. */
export function drawSettingsPage(box: HTMLElement): void {
  box.classList.remove("nt", "slotted");
  box.classList.add("st");
  if (pane) return keepIn(box, pane.node);
  void frame().then((p) => {
    if (workPlacer?.tabs.shownTab().page === SETTINGS) keepIn(box, p.node);
  });
}

/** `el` shown in the box of a tab showing nothing: the frames kept in it -- Settings', the new tab's page's (the
 * Launcher's, a slot's pane: slots.ts), the frame host's, made there -- hidden but `el`, never moved (moving a frame
 * loads it anew); the rest of what the box held removed, `el` put in it if it is none of them (a note of the page's). */
export function keepIn(box: HTMLElement, el: HTMLElement): void {
  const kept = (c: Element) => c === pane?.node || c.classList.contains("slot-pane");
  for (const c of [...box.children]) if (c !== el && !kept(c)) c.remove();
  if (el.parentElement !== box && !kept(el)) box.append(el);
  const settingsWas = pane ? pane.node.hidden : false;
  for (const c of [...box.children]) if (kept(c)) (c as HTMLElement).hidden = c !== el;
  if (pane && el === pane.node && settingsWas) pane.shownAgain(); // (a theme picked while it was out of sight)
}

/** Settings' tab closed (its ×): its frame stays, hidden, for the next open. */
async function closeSettings(): Promise<void> {
  await workPlacer?.tabs.closePage(SETTINGS);
}
