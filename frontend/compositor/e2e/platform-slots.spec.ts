// The screen's own places (protocol 1.4: a manifest's `[panel] slot`, a first party app's alone, one app a slot): the
// side column, the overlay over the screen, the bottom right corner, a new tab's page -- each its app's panel, drawn
// there by the page and not in a task, the list giving it no row. The test apps are tests/first_party_apps/ (Dock,
// Veil, Nook, Launch), first party as a test makes one, on the platform's own dashboard.
import { open } from "./home";
import { expect, test } from "./test";

const ready = '[data-ready="1"]';

test("each slot's app drawn in its place: the side column, the corner as tall as it asks, a new tab's page", async ({
  page,
}) => {
  await open(page);
  const side = page.locator("#slot-side > .app-pane[data-app=dock]");
  await expect(side.frameLocator("iframe").locator(`body${ready} #said`)).toHaveText("Dock: the side slot");
  const sideBox = (await side.boundingBox())!;
  expect(sideBox.x).toBeLessThan(5); // at the screen's left, beside the list
  expect(sideBox.width).toBeGreaterThan(200);
  const corner = page.locator("#slot-corner");
  await expect(corner.frameLocator("iframe").locator(`body${ready}`)).toHaveAttribute("data-height", "120");
  await expect(corner).toBeVisible();
  expect(Math.round((await corner.boundingBox())!.height)).toBe(120);
  // no row in the list for them: they are there always
  await expect(page.locator("#agents .agent[data-key*=dock], #agents .agent[data-key*=nook]")).toHaveCount(0);
  await page.locator(".lay-tab-add").click(); // a new tab: Launch's page in it
  const launched = page.locator(".work > .lay-empty.slotted:not([hidden]) > .app-pane[data-app=launch]");
  await expect(launched.frameLocator("iframe").locator("#said")).toHaveText("Launch: the new_tab slot");
});

test("the overlay opens over the screen from the palette, and closes by Esc and by its own ui.close", async ({
  page,
}) => {
  await open(page);
  const overlay = page.locator("#slot-overlay");
  await expect(overlay.locator(".app-pane[data-app=veil]")).toHaveCount(1); // (placed, out of sight)
  await expect(overlay).toBeHidden();
  await page.locator("#top-status .top-palette").click();
  await page.getByRole("dialog", { name: "Commands" }).getByRole("combobox").fill("veil");
  await page.keyboard.press("Enter");
  await expect(overlay).toBeVisible();
  await expect(overlay.locator(".app-pane[data-app=veil]").frameLocator("iframe").locator("#said")).toHaveText(
    "Veil: the overlay slot",
  );
  await page.keyboard.press("Escape"); // (its frame focused: the kit hands the page its Esc)
  await expect(overlay).toBeHidden();
  await page.locator("#top-status .top-palette").click();
  await page
    .getByRole("dialog", { name: "Commands" })
    .getByRole("option", { name: /Open Veil/ })
    .click();
  await expect(overlay).toBeVisible();
  await overlay.locator(".app-pane[data-app=veil]").frameLocator("iframe").locator("#close").click();
  await expect(overlay).toBeHidden();
});
