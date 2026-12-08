// A ROW'S CARD UNDER A POINTER AT REST (apps/sidebar's list/hover-card.ts, `pointer`): an app joining an actor's task
// while the pointer rests on its row -- the row drawn again as the task's, Chromium telling the Sidebar's frame the new
// row is under the pointer (pointerover, no move) -- brings up no card of the task's over the app's new panel; the
// pointer moved on the row, it does. (Found in the desktop app's links.spec: a Browser opened from a link of the actor's
// joined its task, the task's card came up over the Browser's panel -- its native page hidden under it -- and stayed.)
import { expect, oneProcess, test } from "./test";
import { CLAUDE, GATHERER, open } from "./home";
import { popupPage, side } from "./sidebar";

oneProcess(); // (a hover across frames: e2e/test.ts)

const CLAUDE_CHANNEL = "5f0c2a2e-8d1b-4c7e-9a3f-1b2c3d4e5f60";

test("an app joining the task of the actor under a resting pointer brings up no card till the pointer moves", async ({
  page,
}) => {
  await open(page);
  const row = side(page).locator("#agents .agent", { hasText: CLAUDE }).first();
  await row.hover(); // its card, the actor's
  const card = popupPage(page).locator("#actor-card");
  await expect(card).toBeVisible();
  const at = (await row.boundingBox())!;
  // a Notepad given to the actor, not by the pointer: its task now, the row drawn again as the task's
  const r = await page.request.post("/api/apps/open", {
    data: { app: "notepad", gatherer: GATHERER, folder: "/w/at-rest", channel: CLAUDE_CHANNEL },
  });
  expect(r.ok()).toBe(true);
  const task = side(page).locator("#agents .agent.task", { hasText: CLAUDE });
  await expect(task).toHaveCount(1);
  await page.waitForTimeout(1500); // (a card would be up by now: HOVER_WAIT, and the home's follow)
  await expect(popupPage(page).locator("#actor-card")).toHaveCount(0); // none over what joined, the pointer still
  // the pointer moved on the row: its card, the task's
  await page.mouse.move(at.x + at.width / 2 + 6, at.y + at.height / 2);
  await expect(card).toBeVisible();
  await expect(card).toContainText("Notepad");
});
