// The panels' FRAMES HELD AT THEIR SIZES while a bar between them is dragged (core/page/held-frames.ts): a frame resized
// is drawn by the page only once its own page has drawn itself at its new size, so a frame resized at every move of the
// pointer cost the page every second or third frame of the drag. While the pointer moves, none is resized: each keeps
// its size, where it was on the screen as its box grows or shrinks on its side toward the bar (Chat's pane under a
// Notepad, the bar between them dragged up: Chat's frame stays put, its pane taller over it; the Notepad's stays at its
// pane's top, cut short); its box clips it, and shows the frame's own colour past it. Once the pointer rests, and once
// the drag is over, each frame is as large as its box.
import type { FrameLocator, Locator, Page } from "@playwright/test";
import { expect, paneChat, test } from "./test";
import { CLAUDE, open } from "./home";
import { addNotepad } from "./task-home";
import { side } from "./sidebar";

const notes = (page: Page) => page.locator("#top-row > .app-pane[data-app=notepad]");
type R = { x: number; y: number; w: number; h: number };
type Look = {
  t: number;
  chat: R;
  chatBox: R;
  note: R;
  noteBox: R;
  boxColour: string;
  frameColour: string;
  clip: string;
};

/** Each resize of a frame's page, when (ms since the epoch: the same clock in every process). */
async function countResizes(frame: FrameLocator): Promise<void> {
  await frame.locator(":root").evaluate(() => {
    const w = window as unknown as { __resized: number[] };
    w.__resized = [];
    addEventListener("resize", () => w.__resized.push(performance.timeOrigin + performance.now()));
  });
}
const resizes = (frame: FrameLocator): Promise<number[]> =>
  frame.locator(":root").evaluate(() => (window as unknown as { __resized: number[] }).__resized);

/** The page's look at each of its frames from now on (requestAnimationFrame): Chat's frame and its box, the Notepad's
 * frame and its box -- and the moves of the pointer, when. */
async function watch(page: Page): Promise<void> {
  await page.evaluate(() => {
    const w = window as unknown as { __looks: Look[]; __moves: number[] };
    w.__looks = [];
    w.__moves = [];
    const r = (e: Element): R => {
      const b = e.getBoundingClientRect();
      return { x: b.x, y: b.y, w: b.width, h: b.height };
    };
    const chat = document.querySelector("#pane-here iframe.app-frame")!,
      note = document.querySelector("#top-row > .app-pane[data-app=notepad] > iframe")!;
    addEventListener(
      "pointermove",
      (ev) => ev.buttons & 1 && w.__moves.push(performance.timeOrigin + performance.now()),
      true,
    );
    const look = () => {
      w.__looks.push({
        t: performance.timeOrigin + performance.now(),
        chat: r(chat),
        chatBox: r(chat.parentElement!),
        note: r(note),
        noteBox: r(note.parentElement!),
        boxColour: getComputedStyle(chat.parentElement!).backgroundColor,
        frameColour: getComputedStyle(chat).backgroundColor,
        clip: getComputedStyle(chat.parentElement!).overflow,
      });
      requestAnimationFrame(look);
    };
    requestAnimationFrame(look);
  });
}
const looks = (page: Page) =>
  page.evaluate(() => {
    const w = window as unknown as { __looks: Look[]; __moves: number[] };
    return { __looks: w.__looks, __moves: w.__moves };
  });

/** Two places the same, but for a fraction of a pixel. */
const same = (a: R, b: R) => ["x", "y", "w", "h"].every((k) => Math.abs(a[k as keyof R] - b[k as keyof R]) < 0.5);
/** The frame filling its box (Chat's: all of it; the Notepad's: all of its panel). */
const fills = (f: R, b: R) =>
  Math.abs(f.x - b.x) < 1 && Math.abs(f.w - b.w) < 1 && Math.abs(f.y + f.h - (b.y + b.h)) < 1;

test("a bar dragged: the panels' frames keep their sizes while the pointer moves, and take their boxes' once it rests or lets go", async ({
  page,
}) => {
  await open(page);
  const claude = side(page).locator("#agents .agent", { hasText: CLAUDE });
  await claude.click();
  await addNotepad(page, claude);
  await expect(notes(page)).toHaveCount(1);
  const chat = paneChat(page.locator("#pane-here")),
    note = notes(page).frameLocator("iframe");
  await expect(chat.locator("#main")).toBeVisible();
  const bar: Locator = page.locator(".lay-bar.thick");
  await expect(bar).toHaveCount(1);
  await countResizes(chat);
  await countResizes(note);
  await watch(page);
  const b = (await bar.boundingBox())!,
    x = b.x + b.width / 2,
    y = b.y + b.height / 2;
  await page.mouse.move(x, y);
  await page.waitForTimeout(100); // (its looks begun)
  await page.mouse.down();
  // dragged 60 px up in steps, a move as soon as the last is made: Chat's pane taller, the Notepad's shorter
  await page.mouse.move(x, y - 60, { steps: 12 });
  const moved = await looks(page);
  // at rest, still pressed: every frame as large as its box
  await page.waitForTimeout(400);
  const rested = (await looks(page)).__looks.at(-1)!;
  expect(fills(rested.chat, rested.chatBox), JSON.stringify(rested)).toBe(true);
  expect(fills(rested.note, rested.noteBox), JSON.stringify(rested)).toBe(true);
  await page.mouse.move(x, y - 80, { steps: 4 });
  await page.mouse.up();
  await expect(page.locator(".work[data-resizing]")).toHaveCount(0);

  // while the pointer moved, no frame resized -- the moves a burst, each well within the rest's time of the one before
  // (a moment between two moves longer than a hand's -- a slow machine's -- left out: the pointer may have rested there)
  const moves = moved.__moves,
    first = moves[0];
  expect(moves.length).toBeGreaterThanOrEqual(10);
  const moving = (t: number) => {
    const i = moves.findIndex((m) => m >= t);
    return i > 0 && moves[i] - moves[i - 1] < 50;
  };
  const during = async (frame: FrameLocator) => (await resizes(frame)).filter(moving);
  expect(await during(chat)).toEqual([]);
  expect(await during(note)).toEqual([]);
  // ... each where it was on the screen, its box moving round it: Chat's taller at its top over it, the Notepad's
  // shorter at its bottom, cutting it short -- the box clipping its frame, in its frame's colour past it
  const before = moved.__looks.filter((l) => l.t < first).at(-1)!;
  const held = moved.__looks.filter((l) => moving(l.t));
  expect(held.length).toBeGreaterThan(0);
  // (the looks a slow engine took while the moves came: the boxes moved some way, at least)
  expect(Math.max(...held.map((l) => l.chatBox.h))).toBeGreaterThan(before.chatBox.h + 5);
  expect(Math.min(...held.map((l) => l.noteBox.h))).toBeLessThan(before.noteBox.h - 5);
  for (const l of held) {
    expect(same(l.chat, before.chat), JSON.stringify([l, before])).toBe(true);
    expect(same(l.note, before.note), JSON.stringify([l, before])).toBe(true);
    expect(l.clip).toBe("clip");
    expect(l.boxColour).toBe(l.frameColour);
  }
  // let go: each frame as large as its box again
  const end = (await looks(page)).__looks.at(-1)!;
  expect(fills(end.chat, end.chatBox), JSON.stringify(end)).toBe(true);
  expect(fills(end.note, end.noteBox), JSON.stringify(end)).toBe(true);
  expect(end.clip).not.toBe("clip");
});
