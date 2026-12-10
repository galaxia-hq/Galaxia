// THE DESKTOP APP'S WINDOWS, PLAYED (step 29: features/layout/windows.ts): its preload's agApp as a page of the app's
// has it -- each window asked for kept and made at once, each close of the page's window counted, each drag told kept
// and each end of one, in order with the rest of what the page says; and (29.3) what the page holds, as it tells it,
// and the calls the app makes of the page -- what the other windows hold, another's click to show here, which window is
// in front, a tab of this page's taken by another, the menu's keys -- made by the test (`DesktopWindows`'s). (29.5) Each
// time the page says it is drawn, which of its panels in sight were drawn then. (29.6) A web page asked to be opened
// away from the page, handed it.
import type { Page } from "@playwright/test";

export type Place = { x: number; y: number; w: number; h: number };
export type Asked = { spec: Record<string, string>; at: Place | null };
export type Drag = {
  spec: Record<string, string>;
  shot: Place | null;
  hold: { x: number; y: number };
  size: { w: number; h: number };
  around: { l: number; t: number; r: number; b: number };
};
export type Holds = { tasks: string[]; items: string[] };

type Played = {
  agApp: unknown;
  __windows: Asked[];
  __closed: number;
  __drags: Drag[];
  __said: string[];
  __holds: Holds[];
  __drawn: string[];
  __on: Record<string, (...a: unknown[]) => void>;
};

/** The desktop app played for `page`, before it loads. */
export async function desktopWindows(page: Page) {
  await page.addInitScript(() => {
    const w = window as unknown as Played;
    w.__windows = [];
    w.__closed = 0;
    w.__drags = [];
    w.__said = [];
    w.__holds = [];
    w.__drawn = [];
    w.__on = {};
    const on = (name: string) => (cb: (...a: unknown[]) => void) => void (w.__on[name] = cb);
    w.agApp = {
      openWindow: (spec: Record<string, string>, at: Place | null) => {
        w.__windows.push({ spec, at });
        w.__said.push("open");
        return Promise.resolve(true);
      },
      closeWindow: () => void w.__closed++,
      dragOut: (
        spec: Record<string, string>,
        shot: Place | null,
        hold: Drag["hold"],
        size: Drag["size"],
        around: Drag["around"],
      ) => {
        w.__drags.push({ spec, shot, hold, size, around });
        w.__said.push("drag");
        return Promise.resolve(true);
      },
      dragOutEnd: () => void w.__said.push("end"),
      onKey: on("key"),
      tellHolds: (h: Holds) => void w.__holds.push(h),
      onElsewhere: on("elsewhere"),
      goTo: (task: string, group: string, item: string, hand?: string) => {
        w.__said.push(`go ${task} ${group} ${item}${hand ? ` ${hand}` : ""}`); // (29.4: what it hands, a link)
        return Promise.resolve(true);
      },
      onGo: on("go"),
      onFront: on("front"),
      tabOver: (on_: boolean) => void w.__said.push(`over ${on_}`),
      tabIn: (tab: string) => void w.__said.push(`in ${tab}`),
      onTabTaken: on("tabTaken"),
      onOpenUrl: on("openUrl"), // (29.6)
      // (29.5) each panel in sight then, its app's name -- ":drawing", one not drawn yet
      windowDrawn: () =>
        void w.__drawn.push(
          [...document.querySelectorAll<HTMLElement>(".app-pane")]
            .filter((p) => p.checkVisibility({ visibilityProperty: true }))
            .map((p) => `${p.dataset.app}${p.classList.contains("drawing") ? ":drawing" : ""}`)
            .join(" "),
        ),
    };
  });
  const call = (name: string, ...args: unknown[]) =>
    page.evaluate(([n, a]) => (window as unknown as Played).__on[n as string]?.(...(a as unknown[])), [
      name,
      args,
    ] as const);
  return {
    asked: () => page.evaluate(() => (window as unknown as Played).__windows),
    closed: () => page.evaluate(() => (window as unknown as Played).__closed),
    drags: () => page.evaluate(() => (window as unknown as Played).__drags),
    said: () => page.evaluate(() => (window as unknown as Played).__said),
    /** (29.5) each time the page said it is drawn: its panels in sight then */
    drawn: () => page.evaluate(() => (window as unknown as Played).__drawn),
    /** what the page told it holds, last */
    holds: () => page.evaluate(() => (window as unknown as Played).__holds.at(-1) ?? null),
    /** the menu's key `k` (newTab, closeTab) pressed, as the app hands it the page */
    key: (k: string) => call("key", k),
    /** what the other windows hold, told */
    elsewhere: (h: Holds) => call("elsewhere", h),
    /** another window's click on `item` of `group`, to show here -- its app's panel handed `hand` (29.4), if one */
    go: (group: string, item: string, hand?: string) => call("go", group, item, hand),
    /** which window is in front */
    front: (f: { here: boolean; other: boolean }) => call("front", f),
    /** tab `id` of this page's taken by another window's bar */
    tabTaken: (id: string) => call("tabTaken", id),
    /** (29.6) a web page asked to be opened away from the page (a popup, a navigation), handed it -> whether it took it */
    openUrl: (url: string) => call("openUrl", url),
  };
}

/** The page of a window of its own starting with `spec`, in a page of its own (as the desktop app opens one), the app
 * played for it too. */
export async function windowPage(page: Page, spec: Record<string, string>) {
  const other = await page.context().newPage();
  const app = await desktopWindows(other);
  await other.goto(`/?${new URLSearchParams({ window: JSON.stringify(spec) })}`);
  return { page: other, app };
}
