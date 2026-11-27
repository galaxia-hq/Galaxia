// Dragging between apps and the page (protocol 1.4: ui.drag, the `drop` handler; the interface's README, "Slots and
// dragging"): a panel drags something out -- the page drawing its label under the pointer, the press kept by the
// panel's frame -- onto another app's panel that takes drops (Dock, the side slot's: tests/first_party_apps/), which is
// handed it; onto the page, which takes an actor (shown) and nothing it does not know; and the page's own drag (an
// actor's row of the list) onto a panel. The test app is Beacon (tests/platform_apps/beacon/), on the platform's own
// dashboard (playwright.config.ts's "platform" projects).
import type { FrameLocator, Locator, Page } from "@playwright/test";
import { CLAUDE, open } from "./home";
import { expect, oneProcess, test } from "./test";

oneProcess(); // (hovers, drags and pulls across frames: e2e/test.ts)

const CLAUDE_CHANNEL = "5f0c2a2e-8d1b-4c7e-9a3f-1b2c3d4e5f60";

async function openBeacon(page: Page): Promise<{ pane: Locator; panel: FrameLocator }> {
  await expect(page.locator("#slot-side > .app-pane[data-app=dock]")).toBeVisible(); // (the screen's own, placed)
  const row = page.locator("#agents .gatherer-row").first();
  await row.hover();
  await row.locator("button.new-more").click();
  await page.getByRole("menuitem", { name: "Beacon", exact: true }).click();
  const pane = page.locator("#top-row > .app-pane[data-app=beacon]:visible");
  await expect(pane).toHaveCount(1);
  const panel = pane.frameLocator("iframe");
  await expect(panel.locator("body[data-ready='1']")).toHaveCount(1);
  return { pane, panel };
}

/** `chip` of a panel pressed and dragged to (x, y) of the page, let go there. */
async function dragOut(page: Page, chip: Locator, x: number, y: number) {
  const from = (await chip.boundingBox())!;
  await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
  await page.mouse.down();
  await page.mouse.move(x, y, { steps: 8 });
  await page.mouse.up();
}

test("a panel's note dragged onto another app's panel that takes drops: handed it; the label drawn meanwhile", async ({
  page,
}) => {
  await open(page);
  const { panel } = await openBeacon(page);
  const dock = page.locator("#slot-side > .app-pane[data-app=dock]");
  await expect(dock.frameLocator("iframe").locator("body[data-ready='1']")).toHaveCount(1);
  const to = (await dock.boundingBox())!;
  const chip = panel.locator("#chip");
  const from = (await chip.boundingBox())!;
  await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
  await page.mouse.down();
  await page.mouse.move(to.x + to.width / 2, to.y + 200, { steps: 8 });
  await expect(page.locator(".drag-label")).toHaveText("A note from Beacon");
  await expect(dock).toHaveClass(/drop-here/);
  await page.mouse.up();
  await expect(page.locator(".drag-label")).toHaveCount(0);
  await expect(dock.frameLocator("iframe").locator("#dropped")).toHaveText("text: a note");
  await expect(panel.locator("#went")).toHaveText("on dock");
});

test("dragged onto the page: an actor shown, as a click on its row shows it; a note the page takes not", async ({
  page,
}) => {
  await open(page);
  const { panel } = await openBeacon(page);
  const list = (await page.locator("#agents").boundingBox())!; // (the page's own: the list)
  const [x, y] = [list.x + list.width / 2, list.y + list.height - 20];
  await dragOut(page, panel.locator("#chip"), x, y);
  await expect(panel.locator("#went")).toHaveText("nowhere");
  const channel = (await panel.locator("#actor-chip").getAttribute("data-channel"))!;
  await dragOut(page, panel.locator("#actor-chip"), x, y);
  await expect(page.locator(`#agents .agent[data-current=true][data-card$="${channel}"]`)).toHaveCount(1); // shown
});

test("an actor's row dragged from the list onto a panel that takes drops: the panel is handed the actor", async ({
  page,
}) => {
  await open(page);
  const { pane, panel } = await openBeacon(page);
  const row = page.locator("#agents .agent").filter({ hasText: CLAUDE }).first();
  const a = (await row.boundingBox())!,
    b = (await pane.boundingBox())!;
  await page.mouse.move(a.x + 40, a.y + a.height / 2);
  await page.mouse.down();
  await page.mouse.move(a.x + 60, a.y + a.height / 2 + 10, { steps: 4 });
  await page.mouse.move(b.x + 60, b.y + 120, { steps: 10 });
  await expect(pane).toHaveClass(/drop-here/);
  await page.mouse.up();
  await expect(panel.locator("#log li").last()).toHaveText(
    new RegExp(`^dropped actor: ${CLAUDE_CHANNEL} at \\d+,\\d+$`),
  );
});
