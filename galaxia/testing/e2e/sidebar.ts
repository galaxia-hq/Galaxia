// The list of actors as a test reaches it: the Sidebar's (apps/sidebar, Galaxia's own app in the screen's side slot) --
// its frame in the list's column, its rows inside it; its popups -- the hover card, a menu, a start box -- each its own
// page in a frame the page places beside the column.
import { expect, type Locator, type Page } from "./pw";

/** The Sidebar's frame, in the list's column. */
export const SIDEBAR = "#slot-side > .app-pane[data-app=sidebar] > iframe";
/** What is in it: the list (`#agents`), the rail (`#rail`), its head's buttons. */
export const sidebar = (page: Page) => page.frameLocator(SIDEBAR);
/** Its rows: an actor's, a task's, an app's. */
export const sidebarRows = (page: Page) =>
  sidebar(page).locator("#agents .agent");
/** (DESIGN.md 44.8) Each app's line in the list's Apps part with its windows folded under it -- several windows of an
 * app, as the Dock has them -- opened: every app's row then in the list. `until`: a row the test needs, opened again
 * till it shows (the apps reach the list after its actors: a line can come after a first look). */
export async function openAppLines(page: Page, until?: Locator): Promise<void> {
  const folded = sidebar(page).locator(
    '#apps-part .app-kind > button.a-main[aria-expanded="false"]',
  );
  const open = async () => {
    for (let n = 0; n < 50 && (await folded.count()); n++)
      await folded.first().click();
  };
  if (until)
    await expect(async () => {
      await open();
      await expect(until.first()).toBeVisible({ timeout: 500 });
    }).toPass({ timeout: 15_000 });
  await open(); // (and once more: a line come with it -- the row looked for shown under it, open, while it is folded)
}
/** A folder's line in the list, by its name (whole): its "+" (`button.new-actor`, `button.new-more`) and "⋯" over its
 * counts while hovered. A test home's group (galaxia/testing/home.py's) is a folder of its name, holding its actors --
 * step 35: what its group's box became -- so `folderLine(page, GATHERER)` is where its "+" starts things in it. */
export const folderLine = (page: Page, name: string) =>
  sidebar(page)
    .locator("#agents .folder-line")
    .filter({
      has: sidebar(page).locator(".fname", {
        hasText: new RegExp(`^${name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}$`),
      }),
    })
    .first();
/** Its popup open, once the page has placed it and it has grown in -- what a reader can press (the frame the page
 * keeps ready for the next is `.waiting`; one being placed, `.placing`, lets the pointer through; one growing in,
 * `.grow`, is not where it will be) -- and that popup's page. */
export const sidebarPopup = (page: Page) =>
  page.locator(
    ".app-popup[data-app=sidebar]:not(.waiting):not(.placing):not(.grow)",
  );
export const sidebarPopupPage = (page: Page) =>
  sidebarPopup(page).frameLocator("iframe");
/** A row's hover card (its popup), a menu of the list's (its popup: an item is a `menuitem`), a start box. */
export const sidebarCard = (page: Page) =>
  sidebarPopupPage(page).locator("#actor-card");
export const sidebarMenu = (page: Page) =>
  sidebarPopupPage(page).locator(".br-menu");
export const sidebarBox = (page: Page) =>
  sidebarPopupPage(page).locator(".start-box[role=dialog]");

/** Open the app picker for a folder through its More menu. */
export async function openFolderAppMenu(
  page: Page,
  folder: Locator,
): Promise<void> {
  await folder.hover();
  await folder.locator("button.row-more").click();
  await sidebarMenu(page)
    .getByRole("menuitem", { name: "New app…", exact: true })
    .click();
}

/** A home as a test changes it: JSON, read as it comes. */
type LooseHome = ReturnType<typeof JSON.parse>;
/** The home the list follows (the Sidebar's home.watch, on its own connection) passed through `change`, as a test
 * changes the page's own (connection.ts's pageHomeAs): each home the platform sends it -- whole or a change of it -- sent whole
 * instead, the platform's home now (its /api/home, asked by the test) as `change` makes it. Set before the page opens;
 * for apps' own tests, which have no page module to patch a home with. */
export async function sidebarHomeAs(
  page: Page,
  change: (home: LooseHome) => LooseHome,
): Promise<void> {
  const { appOrigin } = await import("./test");
  const host = new URL(appOrigin("sidebar")).host;
  await page.routeWebSocket(
    (url) => url.host === host && url.pathname === "/_galaxia/ws",
    (ws) => {
      const server = ws.connectToServer();
      const watches = new Set<number>();
      let sent = Promise.resolve();
      ws.onMessage((m) => {
        const c =
          typeof m === "string"
            ? (JSON.parse(m) as { id?: number; call?: string })
            : null;
        if (c && c.call === "home.watch" && typeof c.id === "number")
          watches.add(c.id);
        server.send(m);
      });
      server.onMessage((m) => {
        const got =
          typeof m === "string"
            ? (JSON.parse(m) as {
                stream?: unknown;
                item?: { v?: unknown } | null;
              })
            : null;
        const id = typeof got?.stream === "number" ? got.stream : null;
        if (
          id === null ||
          !watches.has(id) ||
          !got?.item ||
          typeof got.item !== "object"
        )
          return ws.send(m);
        const v = got.item.v;
        sent = sent
          .then(async () => {
            const home = await (await page.request.get("/api/home")).json();
            ws.send(
              JSON.stringify({ stream: id, item: { home: change(home), v } }),
            );
          })
          .catch(() => {
            /* the test ended, or its page went, while the home was asked: no one left to send it to */
          });
      });
    },
  );
}
