// A TASK CLOSED (apps/sidebar/panel/src/list/RowViews.tsx's TaskRowView): an app with its own agents -- no bookmark, its
// agents going with their app (one saved before: its filled bookmark, to unsave it); its × closes them and puts its apps
// to sleep (kept, in the task: app_host.py's `sleep_instance`), opened again as it was -- from its row in the list, or
// its tile in the folded rail; in its card, each actor's and each app's own close (an app's closing it for good:
// closeApp), no bookmark -- nothing taken out of it (DESIGN.md step 44). An app on its own: closed from its card or its
// tile.
import type { Page } from "@playwright/test";
import { listViews } from "@galaxia/ui/home/list";
import { expect, oneProcess, test } from "./test";
import { GATHERER, open } from "./home";
import { listCalls, PASS } from "./list-calls";
import { addNotepad, cardOf, taskHome, taskRow } from "./task-home";
import { popupPage, side, folderLine } from "./sidebar";

oneProcess(); // (a card hovered after a press in another frame: e2e/test.ts)

const notepad = (page: Page) => page.locator("#top-row > .app-pane[data-app=notepad]");
// the apps open in the test gatherer, as the server has them (the Monitor's, the home's own, in none)
const instances = async (page: Page) =>
  ((await (await page.request.get(`/api/apps?gatherer=${GATHERER}`)).json()).instances as unknown[]).length;

// the calls closing a task makes: each actor's process closed (agents.close), answered here; each app put to sleep
// (apps.sleep), passed on
async function closings(page: Page) {
  const asked: string[] = [];
  await listCalls(
    page,
    (c) => {
      if (c.call === "apps.sleep") {
        asked.push("sleep");
        return PASS;
      }
      asked.push(`stop ${String(c.channel)}`);
      return null;
    },
    /^agents\.close$|^apps\.sleep$/,
  );
  return asked;
}

test("a task has no bookmark -- one saved before, its filled one unsaves it; its × closes its actors and puts its apps to sleep", async ({
  page,
}) => {
  await taskHome(page, true, true);
  const asked = await closings(page);
  await open(page);
  const row = taskRow(page);
  await addNotepad(page, row);
  const notes = page.locator("#top-row > .app-pane[data-app=notepad]");
  await expect(notes).toHaveCount(1);
  const home = await (await page.request.get("/api/home")).json();
  const channels: string[] = Object.keys(listViews(home).tasks.tasked).filter((k) => !k.startsWith("app:"));
  expect(channels).toHaveLength(2);
  const saved = async () =>
    Object.keys((await (await page.request.get("/api/home")).json()).saved?.[GATHERER] || {}).sort();
  try {
    await page.mouse.move(0, 0);
    await row.hover();
    const save = row.locator(".a-acts .save-btn");
    await expect(row.locator(".a-acts .close-btn")).toBeVisible();
    await expect(save).toHaveCount(0); // its agents go with its app: nothing to save
    for (const channel of channels)
      // saved before (an older Galaxia's bookmark): filled, to unsave them
      await page.request.post("/api/saved", { data: { gatherer: GATHERER, channel, saved: true } });
    await expect(save).toHaveClass(/\bon\b/);
    await save.click(); // unsaved: every actor in it, and the bookmark gone
    await expect.poll(saved).toEqual([]);
    await expect(save).toHaveCount(0);
    await row.locator(".a-acts .close-btn").click(); // closed: its actors' processes, its app asleep, its panel gone
    await expect.poll(() => [...asked].sort()).toEqual(["sleep", ...channels.map((c) => `stop ${c}`)].sort());
    await expect(notes).toHaveCount(0);
    await page.mouse.move(0, 0);
    await row.click(); // opened again: as it was left, its app's panel back
    await expect(notes).toHaveCount(1);
  } finally {
    for (const channel of channels)
      await page.request.post("/api/saved", { data: { gatherer: GATHERER, channel, saved: false } });
  }
});

test("in a task's card each actor has its own close, no bookmark, and nothing to take it out", async ({ page }) => {
  await taskHome(page, true, true);
  const asked = await closings(page);
  await open(page);
  const card = await cardOf(page, taskRow(page));
  const actors = card.locator(".c-task-row:not(.c-app-row)");
  await expect(actors).toHaveCount(2);
  for (const r of await actors.all()) {
    await expect(r.locator(".save-btn")).toHaveCount(0); // (it goes with its app)
    await expect(r.locator(".close-btn")).toHaveCount(1);
    await expect(r.locator(".take-out")).toHaveCount(0); // (nothing taken out of a task: DESIGN.md step 44)
  }
  const first = actors.first(),
    channel = await first.locator(".nm").textContent();
  await first.locator(".close-btn").click(); // that actor alone closed
  await expect.poll(() => asked.length).toBe(1);
  expect(asked[0]).toMatch(/^stop /);
  expect(channel).toBeTruthy();
});

test("in the folded rail, a task's tile has its row's ×, left of its app's face, and no bookmark", async ({ page }) => {
  await taskHome(page, true, true);
  const asked = await closings(page);
  await open(page);
  await addNotepad(page, taskRow(page));
  await expect(notepad(page)).toHaveCount(1);
  const home = await (await page.request.get("/api/home")).json();
  const channels: string[] = Object.keys(listViews(home).tasks.tasked).filter((k) => !k.startsWith("app:"));
  await side(page).locator("#agents .lb-fold").click();
  const tile = side(page).locator("#rail .r-task");
  await expect(tile).toHaveCount(1);
  try {
    await page.mouse.move(0, 0);
    await tile.hover();
    const close = tile.locator(".close-btn");
    await expect(close).toHaveCSS("opacity", "1");
    await expect(tile.locator(".save-btn")).toHaveCount(0); // its agents go with its app: nothing to save
    const [face, c] = [await tile.locator(".r-pic > .app-face").boundingBox(), await close.boundingBox()];
    expect(c!.x + c!.width).toBeLessThanOrEqual(face!.x); // left of its face
    await close.click(); // closed: its actors' processes, its app asleep, its panel gone
    await expect.poll(() => [...asked].sort()).toEqual(["sleep", ...channels.map((c) => `stop ${c}`)].sort());
    await expect(notepad(page)).toHaveCount(0);
    expect(await instances(page)).toBe(2); // asleep, not closed: still in the task (its Notepad, and the Pair it is)
  } finally {
    for (const channel of channels)
      await page.request.post("/api/saved", { data: { gatherer: GATHERER, channel, saved: false } });
  }
});

test("in a task's card an app has its own close: the app closed for good, gone from the task and its card", async ({
  page,
}) => {
  await taskHome(page, true);
  await open(page);
  const row = taskRow(page);
  await addNotepad(page, row);
  await expect(notepad(page)).toHaveCount(1);
  const card = await cardOf(page, row);
  const app = card.locator(".c-app-row", { hasText: "Notepad" });
  await expect(app.locator(".close-btn")).toHaveCount(1);
  await expect(app.locator(".take-out")).toHaveCount(0); // (nothing taken out of a task: DESIGN.md step 44)
  await app.locator(".close-btn").click();
  await expect(notepad(page)).toHaveCount(0);
  await expect.poll(() => instances(page)).toBe(1); // (the Pair the task is, left: no panel of its own)
  await expect(card.locator(".c-app-row")).toHaveCount(0);
  await expect(side(page).locator("#agents .agent.app-row")).toHaveCount(0); // closed: not a row of its own either
  await expect(row.locator(".app-face")).toHaveCount(0); // (no app shown: its actors' faces)
});

test("an app on its own is closed from its card's × or its tile's × in the folded rail", async ({ page }) => {
  await taskHome(page, false);
  await open(page);
  const notepadAlone = async () => {
    const gatherer = folderLine(page, GATHERER); // a Notepad with no agent: a row of its own
    await gatherer.hover();
    await gatherer.locator("button.new-more").click();
    await popupPage(page).locator(".row-menu[role=menu]").getByText("Notepad", { exact: true }).click();
    await expect(notepad(page)).toHaveCount(1);
  };
  await notepadAlone();
  const row = side(page).locator("#agents .agent.app-row");
  await expect(row).toHaveCount(1);
  await (await cardOf(page, row)).locator(".c-acts .act.close").click();
  await expect(row).toHaveCount(0);
  await expect(notepad(page)).toHaveCount(0);
  await expect.poll(() => instances(page)).toBe(0);

  await notepadAlone();
  await page.mouse.move(0, 0);
  await side(page).locator("#agents .lb-fold").click();
  const tile = side(page).locator("#rail .r-app");
  await expect(tile).toHaveCount(1);
  await tile.hover();
  const close = tile.locator(".close-btn");
  await expect(close).toHaveCSS("opacity", "1");
  await close.click();
  await expect(tile).toHaveCount(0);
  await expect(notepad(page)).toHaveCount(0);
  await expect.poll(() => instances(page)).toBe(0);
});
