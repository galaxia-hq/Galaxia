// Notepad's own browser tests: its panel, on its own origin, talking to Galaxia over the panel kit -- a note the user adds
// stored and shown, one an agent's tool adds told to the panel, a file its backend writes served by the dashboard, the
// keyboard asked for. Galaxia's helpers (./galaxia: test with its checks, the test home and its actors) are linked in by
// playwright.config.ts.
import type { FrameLocator, Locator, Page } from "@playwright/test";
import { appFrame, appOrigin, expect, test } from "./galaxia/test";
import { CLAUDE, GATHERER, openActor } from "./galaxia/home";

async function openNotepad(
  page: Page,
): Promise<{ pane: Locator; panel: FrameLocator; instance: string }> {
  const row = page.locator("#agents .gatherer-row").first();
  await row.hover();
  await row.locator("button.new-more").click();
  await page
    .locator(".row-menu[role=menu]")
    .getByText("Notepad", { exact: true })
    .click();
  const pane = page.locator("#top-row > .app-pane[data-app=notepad]");
  await expect(pane).toHaveCount(1);
  const panel = pane.frameLocator("iframe");
  await expect(panel.locator("body[data-ready='1']")).toHaveCount(1);
  const src = (await pane.locator("iframe").getAttribute("src")) || "";
  return {
    pane,
    panel,
    instance: new URL(src).searchParams.get("instance") || "",
  };
}

test("its panel opens on its own origin, and a note added there is kept and shown", async ({
  page,
  request,
}) => {
  await openActor(page, CLAUDE);
  const { pane, panel, instance } = await openNotepad(page);
  expect(await pane.locator("iframe").getAttribute("src")).toMatch(
    new RegExp(`^${appOrigin("notepad")}/\\?`),
  );
  await panel.locator("#text").fill("buy milk");
  await panel.locator("#add button").click();
  await expect(panel.locator("#notes li", { hasText: "buy milk" })).toHaveCount(
    1,
  );
  const q = `app=notepad&gatherer=${GATHERER}&instance=${instance}&types=notepad.added`;
  type Events = { events: { payload: { text: string } }[] };
  const kept = async () =>
    ((await (await request.get(`/api/apps/events?${q}`)).json()) as Events)
      .events;
  await expect
    .poll(async () => (await kept()).map((e) => e.payload.text))
    .toContain("buy milk");
});

test("a note an agent's tool adds reaches the panel, and its backend's word", async ({
  page,
  request,
}) => {
  await openActor(page, CLAUDE);
  const { panel, instance } = await openNotepad(page);
  const r = await request.post("/api/apps/call", {
    data: {
      app: "notepad",
      gatherer: GATHERER,
      instance,
      tool: "add",
      args: { text: "from a tool" },
    },
  });
  expect(r.ok()).toBe(true);
  await expect(panel.locator("#said")).toHaveText("kept: from a tool");
  await expect(
    panel.locator("#notes li", { hasText: "from a tool" }),
  ).toHaveCount(1);
});

test("its notes exported: a file its backend writes, served by the dashboard in ranges", async ({
  page,
}) => {
  await openActor(page, CLAUDE);
  const { panel } = await openNotepad(page);
  await panel.locator("#text").fill("call Maya");
  await panel.locator("#add button").click();
  await expect(
    panel.locator("#notes li", { hasText: "call Maya" }),
  ).toHaveCount(1);
  const got = await appFrame(page, "notepad")!.evaluate(async () => {
    const href = (
      document.getElementById("export") as HTMLAnchorElement
    ).href.replace("dl=1", "dl=");
    const whole = await fetch(href);
    const part = await fetch(href, { headers: { Range: "bytes=0-1" } });
    return {
      status: whole.status,
      text: await whole.text(),
      type: whole.headers.get("content-type"),
      partial: part.status,
      start: await part.text(),
    };
  });
  expect(got.status).toBe(200);
  expect(got.text).toContain("- call Maya\n");
  expect(got.type).toMatch(/^text\/markdown/);
  expect([got.partial, got.start]).toEqual([206, "- "]);
});

test("the keyboard asked for by its script: the page gives the panel's frame the keys", async ({
  page,
}) => {
  await openActor(page, CLAUDE);
  const { pane, panel } = await openNotepad(page);
  await page.locator("#agents").click({ position: { x: 5, y: 5 } }); // the keys the page's, not the panel's
  expect(
    await pane.locator("iframe").evaluate((f) => document.activeElement === f),
  ).toBe(false);
  // asked by its own code, with no click of the user's in it (a panel made anew putting its cursor back): Firefox
  // keeps a frame's script from taking the keys from the page, so the panel asks the page (ui.request_focus)
  await appFrame(page, "notepad")!.evaluate(async () => {
    await (
      window as unknown as {
        notes: { ui: { requestFocus: () => Promise<void> } };
      }
    ).notes.ui.requestFocus();
    document.getElementById("text")!.focus();
  });
  await expect(panel.locator("#text")).toBeFocused();
  expect(
    await pane.locator("iframe").evaluate((f) => document.activeElement === f),
  ).toBe(true);
  await page.keyboard.type("typed");
  await expect(panel.locator("#text")).toHaveValue("typed");
});
