// CHAT KEEPS THE READER'S PLACE (apps/chat's chat/follow.ts): the conversation is where the reader left it -- at its end,
// or a turn at a place on the screen -- whatever its pane went through meanwhile: its screen tab left and shown again
// (the page's own pane showing the other tab's actor meanwhile: its conversation taken from the page and put back),
// another actor shown in its pane by ⌥ and this one again, the pane minimized and shown whole, new turns come while it
// was away, its window made narrower. Read to its end: at its end, the new turns too. Further up: the same turn where
// it was -- by the turn, not by the pixels: what is drawn around it may have changed -- its earlier turns pulled in still
// drawn. (Its pane out of sight and shown again: chat-place-shown.spec.ts.)
import type { Page } from "@playwright/test";
import { chat, chatAs, expect, oneProcess, test } from "./test";
import { AT, CLAUDE, CODEX, openActor } from "./home";
import { addNotepad } from "./task-home";
import { side } from "./sidebar";

oneProcess(); // (wheels and pulls across frames: e2e/test.ts)

const CLAUDE_CHANNEL = "5f0c2a2e-8d1b-4c7e-9a3f-1b2c3d4e5f60";
const talk = (page: Page) => chat(page).locator("#main .fl-talk");
const tabs = (page: Page) => page.locator(".lay-tabs:visible .lay-tab");
const row = (page: Page, text: string) => side(page).locator("#agents .agent", { hasText: text });

interface Place {
  fromEnd: number;
  turn: string;
  y: number;
  drawn: string;
}
/** Where the reader is: how far from its end, the first turn whose bottom is in sight and how far below the box's top
 * its top is, and the turns drawn. */
const placeOf = (page: Page): Promise<Place> =>
  talk(page).evaluate((n) => {
    const top = n.getBoundingClientRect().top;
    const turns = [...n.querySelectorAll<HTMLElement>(".fl-item > .fl-turn")];
    const at = turns.find((t) => t.getBoundingClientRect().bottom > top + 1);
    return {
      fromEnd: Math.round(n.scrollHeight - n.scrollTop - n.clientHeight),
      turn: at?.id ?? "",
      y: at ? Math.round(at.getBoundingClientRect().top - top) : 0,
      drawn: turns.map((t) => t.id.slice(8)).join(" "),
    };
  });
/** The place once it holds still (a wheel's scroll run out). */
async function settled(page: Page): Promise<Place> {
  let was = "";
  for (;;) {
    await page.waitForTimeout(150);
    const p = await placeOf(page);
    if (JSON.stringify(p) === was) return p;
    was = JSON.stringify(p);
  }
}
/** The conversation where the reader left it, `was` -- and there still a moment later (nothing moves it after). */
async function backAt(page: Page, was: Place) {
  const same = (p: Place) =>
    was.fromEnd <= 1 ? { end: p.fromEnd <= 1 } : { end: p.fromEnd <= 1, turn: p.turn, y: p.y, drawn: p.drawn };
  await expect.poll(async () => same(await placeOf(page))).toEqual(same(was));
  await page.waitForTimeout(600);
  expect(same(await placeOf(page))).toEqual(same(was));
}

/** The page's clock moved on by a second: a pull counts only a while after the conversation reached its top. */
async function later(page: Page) {
  const now = await page.evaluate(() => Date.now());
  await page.clock.setFixedTime(new Date(now + 1000));
}
/** Claude's conversation, its box shorter than it: read to its end. */
async function atItsEnd(page: Page): Promise<Place> {
  await page.setViewportSize({ width: 1300, height: 440 });
  await openActor(page, CLAUDE);
  await expect(chat(page).locator("#main .fl-earlier")).toHaveText("10 earlier turns · scroll up for more");
  await talk(page).hover();
  await page.mouse.wheel(0, 2000);
  const p = await settled(page);
  expect(p.fromEnd).toBeLessThanOrEqual(1);
  expect(await talk(page).evaluate((n) => n.scrollTop)).toBeGreaterThan(0); // longer than its box
  return p;
}
/** Claude's conversation with its earlier turns pulled in, read halfway down: a turn at the top, not its end. */
async function halfway(page: Page): Promise<Place> {
  for (const left of ["5 earlier turns · scroll up for more", null]) {
    await talk(page).evaluate((n) => (n.scrollTop = 0));
    await talk(page).hover();
    await page.mouse.wheel(0, -200);
    await page.waitForTimeout(100);
    await later(page);
    await page.mouse.wheel(0, -200);
    if (left) await expect(chat(page).locator("#main .fl-earlier")).toHaveText(left);
    else await expect(chat(page).locator("#main .fl-earlier")).toHaveCount(0);
  }
  await talk(page).evaluate((n) => (n.scrollTop = 0));
  await settled(page);
  const span = await talk(page).evaluate((n) => n.scrollHeight - n.clientHeight);
  expect(span).toBeGreaterThan(300); // (room to be halfway, far from either end)
  await page.mouse.wheel(0, Math.round(span / 2)); // the reader's own scroll down, halfway
  const p = await settled(page);
  expect(p.fromEnd).toBeGreaterThan(100);
  expect(p.drawn).toBe(Array.from({ length: 15 }, (_, n) => n).join(" "));
  return p;
}
const upIt = async (page: Page): Promise<Place> => (await atItsEnd(page), halfway(page));

/** Codex's task shown in a tab of its own (the page's own pane showing it), then Claude's tab again. */
async function otherTabAndBack(page: Page) {
  await row(page, CODEX).click();
  await expect(tabs(page)).toHaveCount(2);
  await expect(chat(page).locator("#main #fl-turn-6")).toContainText("Spawn one subagent");
  await tabs(page).nth(0).click();
  await expect(chat(page).locator("#main #fl-turn-14")).toContainText("probe-greet");
}

for (const [where, readTo] of [
  ["at its end", atItsEnd],
  ["further up", upIt],
] as const) {
  test(`${where}: its screen tab left and shown again, the conversation is where the reader left it`, async ({
    page,
  }) => {
    const was = await readTo(page);
    await otherTabAndBack(page);
    await backAt(page, was);
    await otherTabAndBack(page); // and again
    await backAt(page, was);
  });

  test(`${where}: another actor shown in its pane (⌥) and this one again, the conversation is where the reader left it`, async ({
    page,
  }) => {
    const was = await readTo(page);
    await row(page, CODEX).click({ modifiers: ["Alt"] });
    await expect(chat(page).locator("#main #fl-turn-6")).toContainText("Spawn one subagent");
    await expect(tabs(page)).toHaveCount(1);
    await row(page, CLAUDE).click({ modifiers: ["Alt"] });
    await expect(chat(page).locator("#main #fl-turn-14")).toContainText("probe-greet");
    await backAt(page, was);
  });

  test(`${where}: new turns come while its tab is left, the conversation is where the reader left it`, async ({
    page,
  }) => {
    let more = 0;
    // Claude's conversation with `more` turns after its own, the latest over
    const sent = await chatAs(page, (v, of) => {
      if (of.channel !== CLAUDE_CHANNEL || !more) return v;
      const turns = v.turns as { n: number }[];
      const added = Array.from({ length: more }, (_, i) => {
        const n = turns.length + i;
        return {
          n,
          row_id: 900_000 + n,
          at: AT + n,
          end: AT + n + 5,
          text: `And then ${n}?`,
          kind: "user",
          replies: [{ kind: "text", text: `Then ${n + 1}, and a line\n\nunder it, and another.` }],
          calls: 0,
        };
      });
      return { ...v, turns: [...turns, ...added], current: { state: "done", turn: turns.length + more - 1 } };
    });
    const was = await readTo(page);
    await row(page, CODEX).click();
    await expect(tabs(page)).toHaveCount(2);
    more = 2;
    sent.again();
    await tabs(page).nth(0).click();
    await expect(chat(page).locator("#main #fl-turn-16")).toContainText("And then 16?");
    if (was.fromEnd <= 1) await backAt(page, was);
    else await backAt(page, { ...was, drawn: `${was.drawn} 15 16` });
  });
}

test("further up: its pane minimized and shown whole again, the conversation is where the reader left it", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1300, height: 900 });
  await openActor(page, CLAUDE);
  await addNotepad(page, row(page, CLAUDE)); // above it: the pane can be minimized
  await expect(page.locator("#top-row > .app-pane[data-app=notepad]")).toHaveCount(1);
  await expect(chat(page).locator("#main .fl-earlier")).toHaveText("10 earlier turns · scroll up for more");
  const was = await halfway(page);
  await chat(page).locator("button[aria-label='Minimize the chat']:visible").first().click();
  await expect(chat(page).locator("#main > .chat.mini")).toHaveCount(1);
  await chat(page).locator("#main > .chat.mini .mini-hist .mh-row").first().click(); // whole again
  await expect(chat(page).locator("#main > .chat.mini")).toHaveCount(0);
  await backAt(page, was);
});

test("further up: its window made narrower, the same turn where it was -- by the turn, not the pixels", async ({
  page,
}) => {
  const was = await upIt(page);
  await page.setViewportSize({ width: 800, height: 480 }); // its turns' lines wrapped: taller
  await expect.poll(() => talk(page).evaluate((n) => n.clientWidth)).toBeLessThan(600);
  await backAt(page, { ...was, fromEnd: Infinity });
});
