// THE PAGE SHIM: what Chat still asks of the page around it that no call of Galaxia's interface gives yet, a stand-in
// until the step that brings it (DESIGN.md, "The end"), over the page's own messages to the panel (the kit's
// postMessage, MARK; the page answers it for an agent pane alone -- the compositor's features/apps/host.ts):
//
//   appWords(text)   a message an app wrote, drawn with its app's mark and where in the app it came from (a Notes
//                    line's): the installed apps' [asked], their labels and marks, pushed by the page ("apps_said")
//                                                                  -> what the app contributes (step 5)
//
// And `say`, a short note in the page (what went wrong: an image not attached, an Esc not taken): the system tier's
// notify.say now, kept here for the code that says it.
import { MARK } from "@galaxia/protocol";
import { el } from "../core/page/dom";
import { galaxia } from "../core/features";

const params = new URLSearchParams(location.search);
/** The dashboard's origin: the page around the panel (the kit's HOST). */
export const HOST = params.get("host") || "";

interface SaidApp {
  name: string;
  label: string;
  /** its mark's URL (the dashboard's), if it has one */
  mark: string | null;
  asked: { when?: string; pattern?: string; otherwise?: string } | null;
}
let apps: SaidApp[] = [];

/** A short note in the page, for a moment (the system tier's notify.say). */
export function say(text: string): void {
  void galaxia.system.notify.say(String(text)).catch(() => {});
}

/** The app of the installed apps that wrote a message (one holding its [asked] `when`), and its pattern's match. */
function wrote(text: unknown): { app: SaidApp; m: RegExpMatchArray | null } | null {
  if (typeof text !== "string") return null;
  for (const app of apps) {
    const a = app.asked;
    if (!a || !a.when || !text.includes(a.when)) continue;
    let m: RegExpMatchArray | null;
    try {
      m = a.pattern ? text.match(new RegExp(a.pattern)) : null;
    } catch {
      continue;
    }
    return { app, m };
  }
  return null;
}
/** Such a message shown by the user's words alone: the first group of its `pattern` -- under where in the app it came
 * from, with the app's mark, when the pattern has a second group; null, any other message. */
export function appWords(text: unknown): HTMLSpanElement | null {
  const got = wrote(text),
    m = got && got.m;
  if (!got || !m || !m[1]) return null;
  if (!m[2]) return el("span", { class: "tx" }, m[1]);
  const app = got.app;
  return el(
    "span",
    { class: "tx app-said" },
    el(
      "span",
      { class: "app-from" },
      app.mark ? el("img", { src: app.mark, alt: "", draggable: "false" }) : null,
      `From ${app.label} · ${m[2].replace(/\\(.)/g, "$1")}`,
    ),
    el("span", { class: "app-words" }, m[1]),
  );
}
/** The app an actor's role names, as the page said it (its mark on the actor's avatar). */
export const saidApp = (name: string): SaidApp | null => apps.find((a) => a.name === name) || null;

/** What the page pushes the shim: the apps' [asked]. */
export function start(onApps: () => void): void {
  window.addEventListener("message", (ev) => {
    if (ev.source !== window.parent || ev.origin !== HOST) return;
    const m = ev.data as {
      ag?: unknown;
      push?: string;
      value?: unknown;
    } | null;
    if (!m || m.ag !== MARK) return;
    if (m.push === "apps_said") {
      apps = Array.isArray(m.value) ? (m.value as SaidApp[]) : [];
      onApps();
    }
  });
}
