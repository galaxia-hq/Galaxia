// CHAT'S PLACE KEPT AS ITS PANE IS SHOWN AGAIN (apps/chat's chat/follow.ts): its pane out of sight while a new tab's page
// shows -- its frame hidden, laying nothing out -- then its tab shown again: the conversation where the reader left it.
// Shown again, a pane's frame, in a process of its own as shipped (no oneProcess here), is drawn a frame at a passing
// size (no width, 150 high) before the pane is placed; a frame laid out at that size -- here always, as a frame that
// reads a size as its window is resized makes it -- has its long turns wrapped tall, and the list's place in them moved,
// then the size back: what is in sight moved up, the end out of sight. Read to its end: at its end. Further up: the
// same turn where it was.
import type { Page } from "@playwright/test";
import { chat, chatAs, expect, heldStill, test } from "./test";
import { CLAUDE, openActor } from "./home";

const CLAUDE_CHANNEL = "5f0c2a2e-8d1b-4c7e-9a3f-1b2c3d4e5f60";
const talk = (page: Page) => chat(page).locator("#main .fl-talk");
const tabs = (page: Page) => page.locator(".lay-tabs:visible .lay-tab");

/** Where the reader is: how far from its end, the first turn whose bottom is in sight and how far below the box's top
 * its top is. */
const placeOf = (page: Page) =>
  talk(page).evaluate((n) => {
    const top = n.getBoundingClientRect().top;
    const at = [...n.querySelectorAll<HTMLElement>(".fl-item > .fl-turn")].find(
      (t) => t.getBoundingClientRect().bottom > top + 1,
    );
    return {
      end: n.scrollHeight - n.scrollTop - n.clientHeight <= 1,
      turn: at?.id ?? "",
      y: at ? Math.round(at.getBoundingClientRect().top - top) : 0,
    };
  });

test.beforeEach(async ({ page }) => {
  // Claude's turns long: each answer a dozen paragraphs
  await chatAs(page, (v, of) =>
    of.channel !== CLAUDE_CHANNEL
      ? v
      : {
          ...v,
          turns: (v.turns as { n: number }[]).map((t) => ({
            ...t,
            replies: [
              {
                kind: "text",
                text: Array.from(
                  { length: 12 },
                  (_, i) => `Line ${i} of turn ${t.n}: the parser reads each line of the file and keeps what it found.`,
                ).join("\n\n"),
              },
            ],
          })),
        },
  );
  // Chat's frame laid out at each size its window passes through
  await page.context().addInitScript(() => {
    if (/[?&]host=/.test(location.href))
      addEventListener("resize", () => document.querySelector("#main .fl-talk")?.scrollHeight);
  });
  await page.setViewportSize({ width: 1300, height: 520 });
  await openActor(page, CLAUDE);
  await expect(talk(page).locator("#fl-turn-14")).toBeVisible();
  await expect.poll(async () => (await placeOf(page)).end).toBe(true); // (brought to its end as it is opened)
  await heldStill(talk(page)); // (laid out: a scroll made before is undone, the end it was taken from gone)
});

for (const [where, up] of [
  ["at its end", 0],
  ["further up", 600],
] as const)
  test(`${where}: its pane out of sight while a new tab's page shows, the conversation is where it was when shown again`, async ({
    page,
  }) => {
    await talk(page).evaluate((n, by) => (n.scrollTop = n.scrollHeight - n.clientHeight - by), up);
    await page.waitForTimeout(600); // (nothing else moving it)
    const was = await placeOf(page);
    expect(was.end).toBe(!up);
    await page.locator(".lay-tab-add").click();
    await expect(tabs(page)).toHaveCount(2);
    await expect(page.locator("#pane-here")).toBeHidden();
    await tabs(page).nth(0).click();
    await expect(page.locator("#pane-here")).toBeVisible();
    await expect.poll(() => placeOf(page)).toEqual(was);
    await page.waitForTimeout(600);
    expect(await placeOf(page)).toEqual(was);
  });
