// THE PAGE SHIM: what Chat still asks of the page around it that no call of Galaxia's interface gives yet, each a
// stand-in until the step that brings it (DESIGN.md, "The end"), over the page's own messages to the panel (the kit's
// postMessage, MARK; the page answers it for an agent pane alone -- the compositor's features/apps/host.ts):
//
//   say(text)        a word on the page's status line (what went wrong: an image not attached, an Esc not taken)
//                                                                  -> the system tier's `notify` (step 5)
//   appWords(text)   a message an app wrote, drawn with its app's mark and where in the app it came from (a Notes
//                    line's): the installed apps' [asked], their labels and marks, pushed by the page ("apps_said")
//                                                                  -> the app's contribution (step 5)
//   route(...)       a route of the dashboard's Chat's backend will serve: the History view's records (GET
//                    /api/extracts, GET and POST /api/history/record, POST /api/history/delete) and the reader's own
//                    chat views (GET /api/views; /views/<name>, a script the panel loads from the dashboard's origin)
//                                                                  -> Chat's backend (apps/chat/backend: step 4c's)
import { MARK } from "@galaxia/protocol";
import { el } from "../core/page/dom";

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

const post = (m: Record<string, unknown>) => {
  if (HOST && window.parent !== window) window.parent.postMessage({ ag: MARK, ...m }, HOST);
};

/** A word on the page's status line. */
export function say(text: string): void {
  post({ op: "_say", args: { text: String(text) } });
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

// A route of the dashboard's, asked of the page (which alone may: its own origin), answered by it.
let asked = 0;
const waiting = new Map<number, { done: (v: unknown) => void; fail: (e: Error) => void }>();
/** The dashboard's route `path` (GET, or POST with `body`): its JSON answer. */
export function route<T>(path: string, body?: unknown): Promise<T> {
  const id = ++asked;
  return new Promise<T>((done, fail) => {
    waiting.set(id, { done: done as (v: unknown) => void, fail });
    post({
      op: "_route",
      args: { id, path, ...(body === undefined ? {} : { body }) },
    });
    setTimeout(() => {
      if (waiting.delete(id)) fail(new Error(`${path}: the page did not answer`));
    }, 30_000);
  });
}
/** One of the reader's own chat views (<home>/galaxia/views/<name>.js) run in the panel: its script, from the
 * dashboard's origin. */
export function loadOwnView(name: string): Promise<void> {
  return new Promise<void>((done, fail) => {
    const tag = document.createElement("script");
    tag.src = `${HOST}/views/${encodeURIComponent(name)}`;
    tag.onload = () => done();
    tag.onerror = () => fail(new Error(`${name}: not loaded`));
    document.head.append(tag);
  });
}

/** What the page pushes the shim: the apps' [asked], and each route's answer. */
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
    } else if (m.push === "routed") {
      const v = (m.value || {}) as {
        id?: number;
        ok?: boolean;
        value?: unknown;
        error?: string;
      };
      const w = waiting.get(Number(v.id));
      if (!w) return;
      waiting.delete(Number(v.id));
      if (v.ok) w.done(v.value);
      else w.fail(new Error(v.error || "failed"));
    }
  });
}
