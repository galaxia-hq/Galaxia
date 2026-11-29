// A bar between panels DRAGGED ends however its drag ends (core/page/press-drag.ts), not only on its own release: a drag
// left going keeps the resize cursor over the whole work area and the panels' frames letting the pointer by -- nothing in
// them can be clicked -- until the page is loaded again (in the desktop app, its native pages hidden under their still
// pictures too). Ended by the window losing the keys, by the pointer's capture lost, and by a move with no button held
// (its release gone elsewhere: let go over a native page of the desktop app, frontend/desktop/e2e/drag.spec.ts); each
// time the sizes it reached kept, and the pointer's moves after it nothing to the panels.
import type { Locator, Page } from "@playwright/test";
import { expect, oneProcess, test } from "./test";
import { CLAUDE, open } from "./home";
import { addNotepad } from "./task-home";
import { side } from "./sidebar";

oneProcess(); // (drags across frames: e2e/test.ts)

const box = async (l: Locator) => (await l.boundingBox())!;
const notes = (page: Page) => page.locator("#top-row > .app-pane[data-app=notepad]");

/** Claude's pane under a Notepad, its bar pressed and dragged 60 px up (the pane taller): the pane's height then, and
 * where the pointer is. The pointer's id kept on the page (`__pointer`), for the test to take its capture away. */
async function dragging(page: Page) {
  await open(page);
  const claude = side(page).locator("#agents .agent", { hasText: CLAUDE });
  await claude.click();
  await addNotepad(page, claude);
  await expect(notes(page)).toHaveCount(1);
  const pane = page.locator("#pane-here"),
    bar = page.locator(".lay-bar.thick");
  await expect(bar).toHaveCount(1);
  await page.evaluate(() =>
    addEventListener(
      "pointerdown",
      (ev) => ((window as unknown as { __pointer: number }).__pointer = ev.pointerId),
      true,
    ),
  );
  const b = await box(bar),
    x = b.x + b.width / 2,
    y = b.y + b.height / 2;
  const before = (await box(pane)).height;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x, y - 60, { steps: 6 });
  await expect(page.locator(".work[data-resizing]")).toHaveCount(1);
  await expect(bar).toHaveClass(/\bon\b/);
  await expect.poll(async () => (await box(pane)).height).toBeGreaterThan(before + 40);
  return { pane, bar, x, y: y - 60, height: Math.round((await box(pane)).height) };
}

/** The drag over: no resize cursor, the frames taking the pointer again, the bar not marked -- and the pointer moved on
 * (its button still held, as Playwright has it) changes nothing; let go after, nothing either. */
async function ended(page: Page, d: Awaited<ReturnType<typeof dragging>>) {
  await expect(page.locator(".work[data-resizing]")).toHaveCount(0);
  await expect(d.bar).not.toHaveClass(/\bon\b/);
  expect(
    await notes(page)
      .locator("iframe")
      .evaluate((f) => getComputedStyle(f).pointerEvents),
  ).toBe("auto");
  expect(await page.locator(".work").evaluate((w) => getComputedStyle(w).cursor)).not.toMatch(/resize/);
  await page.mouse.move(d.x, d.y - 80, { steps: 4 });
  await page.mouse.up();
  expect(Math.round((await box(d.pane)).height)).toBe(d.height);
}

test("a bar's drag ends as the window loses the keys (another app in front, a native page of the desktop app)", async ({
  page,
}) => {
  const d = await dragging(page);
  await page.evaluate(() => {
    (document.activeElement as HTMLElement | null)?.blur?.(); // (the keys in no frame of the page's)
    window.dispatchEvent(new FocusEvent("blur"));
  });
  await ended(page, d);
});

test("a bar's drag ends as the pointer's capture is lost", async ({ page }) => {
  const d = await dragging(page);
  await d.bar.evaluate((el) => el.releasePointerCapture((window as unknown as { __pointer: number }).__pointer));
  // (told at once in Chromium; in Firefox and WebKit before the pointer's next event, which it then never moves)
  await page.mouse.move(d.x, d.y - 10);
  await ended(page, d);
});

test("a bar's drag ends at a move with no button held: its release went where the page never heard it", async ({
  page,
}) => {
  const d = await dragging(page);
  await page.evaluate(
    ([x, y]) =>
      window.dispatchEvent(
        new PointerEvent("pointermove", {
          pointerId: (window as unknown as { __pointer: number }).__pointer,
          pointerType: "mouse",
          isPrimary: true,
          buttons: 0,
          clientX: x,
          clientY: y,
          bubbles: true,
        }),
      ),
    [d.x, d.y - 20],
  );
  await ended(page, d);
});

test("a bar's drag kept going while the keys go into a frame of the page's", async ({ page }) => {
  const d = await dragging(page);
  await notes(page)
    .locator("iframe")
    .evaluate((f: HTMLIFrameElement) => {
      f.focus();
      window.dispatchEvent(new FocusEvent("blur"));
    });
  await page.mouse.move(d.x, d.y - 20, { steps: 3 });
  await expect(page.locator(".work[data-resizing]")).toHaveCount(1);
  await expect.poll(async () => Math.round((await box(d.pane)).height)).toBe(d.height + 20);
  await page.mouse.up();
  await expect(page.locator(".work[data-resizing]")).toHaveCount(0);
});
