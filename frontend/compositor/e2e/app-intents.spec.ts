// Which app the page opens, by what each app's manifest says: the "+ ⋯" menu lists each app once -- one that starts an
// agent of its own with "…" (a box asks its folder and harness), any other alone -- and a file asked for (the open-file
// intent) opens in an app that names its type first, else in one that takes any, one of those already open taking it.
// The apps are the test apps (tests/apps/): Notepad and Shelf open alone, Scribe with an agent; Shelf takes a file of
// any type, Scribe a LaTeX source; each panel says what it was handed.
import fs from "node:fs";
import path from "node:path";
import { closePanel, expect, oneProcess, test } from "./test";
import { CLAUDE, openActor } from "./home";
import { appPane, appPanel, claudeRuns, project, raise } from "./app-home";
import { popupPage, side } from "./sidebar";

oneProcess(); // (Esc in a popup of the Sidebar's, which closes it: e2e/test.ts)

test("the menu lists each app once: one with an agent of its own with its box, the others alone", async ({ page }) => {
  await claudeRuns(page); // so the apps with an agent of their own are offered at all
  await openActor(page, CLAUDE);
  const row = side(page).locator("#agents .gatherer-row").first();
  await row.hover();
  await row.locator("button.new-more").click();
  const menu = popupPage(page).locator(".row-menu[role=menu]");
  for (const alone of ["Notepad", "Shelf"]) {
    await expect(menu.getByText(alone, { exact: true })).toHaveCount(1);
    await expect(menu.getByText(`${alone}…`, { exact: true })).toHaveCount(0);
  }
  await expect(menu.getByText("Scribe…", { exact: true })).toHaveCount(1); // with its agent, not also alone
  await expect(menu.getByText("Scribe", { exact: true })).toHaveCount(0);
  await page.keyboard.press("Escape");
});

test("a file asked for opens in the app that names its type, else one that takes any, one open taking it", async ({
  page,
}) => {
  const { plot } = project();
  const dir = path.dirname(plot);
  await openActor(page, CLAUDE);
  await raise(page, "open-file", { path: plot }); // a script: no app names its type -- Shelf takes any
  await expect(appPane(page, "shelf")).toHaveCount(1);
  const shelf = appPanel(page, "shelf").locator("#opened");
  await expect(shelf).toHaveText(`open-file ${plot}`);
  await raise(page, "open-file", { path: path.join(dir, "out.svg") }); // the one open takes it, no other made
  await expect(shelf).toHaveText(`open-file ${path.join(dir, "out.svg")}`);
  await expect(appPane(page, "shelf")).toHaveCount(1);
  // a LaTeX source: Scribe's, which names its type -- but with none open and Shelf open, shown there
  const tex = path.join(dir, "notes.tex");
  fs.writeFileSync(tex, "\\section{Notes}\n");
  await raise(page, "open-file", { path: tex });
  await expect(shelf).toHaveText(`open-file ${tex}`);
  await expect(appPane(page, "scribe")).toHaveCount(0);
  await closePanel(page, appPane(page, "shelf"));
  await expect(appPane(page, "shelf")).toHaveCount(0);
  await raise(page, "open-file", { path: tex }); // none open: a Scribe, on its folder
  await expect(appPane(page, "scribe")).toHaveCount(1);
  await expect(appPanel(page, "scribe").locator("#opened")).toHaveText(`open-file ${tex}`);
  await expect(appPanel(page, "scribe").locator("#folder")).toHaveText(dir);
  await closePanel(page, appPane(page, "scribe"));
});
