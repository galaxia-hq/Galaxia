// The Sidebar's frame as the browser tests reach it (the list of actors: Galaxia's shipped helpers,
// application_layer/testing/e2e/sidebar.ts): its frame in the side slot and its rows, its popups -- the hover card, a
// menu, a start box -- each its own page in a frame the page places -- the calls its panel makes of the page, held
// there, and its own connection routed (sidebarAs: panel-as.ts).
import type { Page } from "@playwright/test";
import { NOW } from "./home";
import { panelAs, type PanelRouted } from "./panel-as";
import { expect } from "./test";

export {
  SIDEBAR as SIDE,
  sidebar as side,
  sidebarRows as sideRows,
  sidebarPopup as sidePopup,
  sidebarPopupPage as popupPage,
  sidebarCard as sideCard,
  sidebarMenu as sideMenu,
  sidebarBox as sideBox,
} from "../../../application_layer/testing/e2e/sidebar";
import { sidebarRows as sideRows } from "../../../application_layer/testing/e2e/sidebar";

/** The Sidebar's own connection routed (set before the page opens): the home it follows passed through `home`, the
 * calls named in `answers` answered by them (PASS: passed on, kept still). */
export const sidebarAs = (
  page: Page,
  opts: {
    home?: (home: Record<string, unknown>) => Record<string, unknown>;
    answers?: Record<string, (args: Record<string, unknown>) => unknown>;
  },
): Promise<PanelRouted> => panelAs(page, "sidebar", opts);

/** The page opened, the Sidebar's rows drawn. */
export async function openSidebar(page: Page, query = "") {
  await page.clock.setFixedTime(new Date(NOW * 1000));
  await page.goto(`/${query ? `?${query}` : ""}`);
  await expect(sideRows(page).first()).toBeVisible();
}

/** The calls of `ops` the Sidebar's panel makes of the page (a `where: "panel"` call: layout.show, ui.popup, ...): each
 * one's args kept, in order (`made(op)`), and -- once `hold(true)` -- taken by the test, told to nothing, never
 * answered. */
export async function sidebarHeld(page: Page, ops: string[]) {
  await page.addInitScript((held: string[]) => {
    const w = window as unknown as { __held: { op: string; args: unknown }[]; __holding: boolean };
    w.__held = [];
    w.__holding = false;
    window.addEventListener(
      "message",
      (ev) => {
        const m = ev.data as { op?: string; args?: unknown } | null;
        if (!m || typeof m.op !== "string" || !held.includes(m.op)) return;
        const from = [...document.querySelectorAll<HTMLIFrameElement>("#slot-side iframe")].some(
          (f) => f.contentWindow === ev.source,
        );
        if (!from) return;
        w.__held.push({ op: m.op, args: m.args });
        if (w.__holding) ev.stopImmediatePropagation();
      },
      true,
    );
  }, ops);
  return {
    hold: (on: boolean) => page.evaluate((v) => ((window as unknown as { __holding: boolean }).__holding = v), on),
    made: (op: string) =>
      page.evaluate(
        (o) =>
          (window as unknown as { __held: { op: string; args: Record<string, unknown> }[] }).__held
            .filter((x) => x.op === o)
            .map((x) => x.args),
        op,
      ),
  };
}
