// AN APP WITH AGENTS OF ITS OWN (apps protocol 1.17, DESIGN.md step 44): Duo (tests/apps/duo), whose manifest's
// [[agents]] say two -- made by the platform as an instance of it opens, named as the entries say, the instance's own:
// listed with it as one row (an app's own agents, what a task now is), its card naming them, opened together (the app
// above, its agents side by side below), and gone with it when it closes (never messaged: forgotten). Nothing in the
// list adds to it or takes from it.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { expect, oneProcess, test } from "./test";
import { GATHERER, open } from "./home";
import { cardOf } from "./task-home";
import { folderLine, side } from "./sidebar";

oneProcess(); // (a card hovered across frames: e2e/test.ts)

type Listed = { gatherers: { name: string; agents: { channel: string; name?: string }[] }[] };

test("an app with agents of its own: made with it, one row, opened together, gone with it", async ({
  page,
  request,
}) => {
  const folder = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "ag-duo-")));
  await open(page);
  const opened = await request.post("/api/apps/open", { data: { app: "duo", gatherer: GATHERER, folder } });
  expect(opened.ok(), await opened.text()).toBe(true);
  const id = String((await opened.json()).id);

  // (DESIGN.md 44.8) filed in the App agents folder: its row there, beside its agents', once the folder is opened
  const appAgents = folderLine(page, "App agents");
  await expect(appAgents).toHaveCount(1);
  await expect(side(page).locator("#agents .agent.task", { hasText: "Duo" })).toHaveCount(0); // (folded: not shown)
  await appAgents.locator(".fbtn").click();
  const row = appAgents
    .locator("xpath=following-sibling::*[1][contains(@class,'f-kids')]")
    .locator(".agent.task", { hasText: "Duo" });
  await expect(row).toHaveCount(1);
  await expect(row.locator(".app-face")).toHaveCount(0);
  await expect(row.locator(".t-face")).toHaveCount(2);
  await expect(side(page).locator('#apps-part [data-dock-app="duo"]')).toBeVisible();
  await expect(row.locator(".save-btn")).toHaveCount(0); // its agents go with it: nothing to save
  await expect(row.locator(".task-add")).toHaveCount(0); // nothing to add to it

  const base = path.basename(folder);
  const card = await cardOf(page, row); // its agents, named as its manifest says, and the app
  await expect(card.locator(".c-task-row:not(.c-app-row)")).toHaveCount(2);
  await expect(card.locator(".c-task-row:not(.c-app-row)", { hasText: `Duo writer · ${base}` })).toHaveCount(1);
  await expect(card.locator(".c-task-row:not(.c-app-row)", { hasText: `Duo checker · ${base}` })).toHaveCount(1);
  await expect(card.locator(".c-app-row", { hasText: "Duo" })).toHaveCount(1);
  await expect(card.locator(".take-out")).toHaveCount(0); // nothing to take out of it

  await page.mouse.move(0, 0);
  await row.click(); // opened together: the app above, its two agents side by side
  await expect(page.locator("#top-row > .app-pane[data-app=duo]")).toHaveCount(1);
  await expect(page.locator("#panes > .pane")).toHaveCount(2);

  const closed = await request.post("/api/apps/close", { data: { gatherer: GATHERER, instance: id } });
  expect(closed.ok(), await closed.text()).toBe(true);
  await expect(row).toHaveCount(0); // gone with it: its agents too (never messaged: forgotten)
  await expect
    .poll(async () => {
      const home = (await (await request.get("/api/home")).json()) as Listed;
      const g = home.gatherers.find((x) => x.name === GATHERER)!;
      return g.agents.filter((a) => /^Duo (writer|checker) /.test(a.name || "")).length;
    })
    .toBe(0);
  fs.rmSync(folder, { recursive: true, force: true });
});
