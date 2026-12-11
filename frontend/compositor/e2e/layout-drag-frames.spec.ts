// A bar between panels dragged: each PANEL LAID OUT TO ITS PANE as the bar goes, the page never waiting for it
// (features/layout/stretch.ts). Each frame beside the bar is made, once, as large as its pane can grow in the drag, and
// its panel is told what its pane shows of it, which the panel kit lays the panel's page out to, there; so the frames
// keep their sizes as the pointer moves -- a frame resized is one the page waits for -- and each panel follows its pane
// all the same: Chat's conversation and its message box at the pane's size at each move, not left as they were with a
// band of nothing beside them. Nothing of a pane shows but its panel: its frame covers it, clipped to it. Let go, each
// frame takes its pane's size, and its panel lays itself out as before.
import type { FrameLocator, Page } from "@playwright/test";
import { expect, paneChat, test } from "./test";
import { CLAUDE, open } from "./home";
import { addNotepad } from "./task-home";
import { side } from "./sidebar";

const notes = (page: Page) => page.locator("#top-row > .app-pane[data-app=notepad]");
type R = { x: number; y: number; w: number; h: number };
type Look = { t: number; chat: R; chatBox: R; note: R; noteBox: R; clip: string };

/** Each of a panel's own frames from now on: when (ms since the epoch, every process's clock), its window's size (its
 * frame's), and where its page's root is laid out in it. */
async function sizes(frame: FrameLocator): Promise<void> {
  await frame.locator(":root").evaluate(() => {
    const w = window as unknown as { __sizes: number[][]; __resized: number[] };
    w.__sizes = [];
    w.__resized = [];
    addEventListener("resize", () => w.__resized.push(performance.timeOrigin + performance.now()));
    const look = () => {
      const r = document.documentElement.getBoundingClientRect();
      w.__sizes.push([
        performance.timeOrigin + performance.now(),
        innerWidth,
        innerHeight,
        r.x,
        r.y,
        r.width,
        r.height,
      ]);
      requestAnimationFrame(look);
    };
    requestAnimationFrame(look);
  });
}
const sizesOf = (frame: FrameLocator) =>
  frame.locator(":root").evaluate(() => {
    const w = window as unknown as { __sizes: number[][]; __resized: number[] };
    return { sizes: w.__sizes, resized: w.__resized };
  });

/** The page's look at each of its frames from now on: Chat's frame and its box, the Notepad's frame and its box, and
 * whether Chat's box clips its frame -- and the moves of the pointer with its button held, when. */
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
        clip: getComputedStyle(chat.parentElement!).overflowY,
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

const near = (a: number, b: number, by = 1) => Math.abs(a - b) < by;
/** `f` covering all of `b`. */
const covers = (f: R, b: R) =>
  f.x <= b.x + 0.5 && f.y <= b.y + 0.5 && f.x + f.w >= b.x + b.w - 0.5 && f.y + f.h >= b.y + b.h - 0.5;
/** The frame filling its box (Chat's: all of it; the Notepad's: all of its panel). */
const fills = (f: R, b: R) => near(f.x, b.x) && near(f.w, b.w) && near(f.y, b.y) && near(f.h, b.h);

test("a bar dragged: each panel laid out to its pane as the bar goes, its frame kept at one size meanwhile", async ({
  page,
}) => {
  await open(page);
  const claude = side(page).locator("#agents .agent:not([data-of-app])", { hasText: CLAUDE });
  await claude.click();
  await addNotepad(page, claude);
  await expect(notes(page)).toHaveCount(1);
  const chat = paneChat(page.locator("#pane-here")),
    note = notes(page).frameLocator("iframe");
  await expect(chat.locator("#main")).toBeVisible();
  const bar = page.locator(".lay-bar.thick");
  await expect(bar).toHaveCount(1);
  await sizes(chat);
  await sizes(note);
  await watch(page);
  const b = (await bar.boundingBox())!,
    x = b.x + b.width / 2,
    y = b.y + b.height / 2;
  await page.mouse.move(x, y);
  await page.waitForTimeout(100); // (its looks begun)
  await page.mouse.down();
  await page.waitForTimeout(300); // (the frames beside the bar made larger, once each panel lays itself out to its pane)
  // dragged 60 px up, a move at a time, each a moment after the last as a hand's: Chat's pane taller (below the bar:
  // its frame held against its bottom), the Notepad's shorter (above it: against its top)
  for (let i = 1; i <= 12; i++) {
    await page.mouse.move(x, y - 5 * i);
    await page.waitForTimeout(16);
  }
  const moved = await looks(page);
  const during = { chat: await sizesOf(chat), note: await sizesOf(note) };
  await page.mouse.up();
  await expect(page.locator(".work[data-resizing]")).toHaveCount(0);
  await page.waitForTimeout(300);

  const moves = moved.__moves,
    first = moves[0],
    last = moves.at(-1)!;
  expect(moves.length).toBeGreaterThanOrEqual(10);
  const going = moved.__looks.filter((l) => l.t > first && l.t <= last);
  expect(going.length).toBeGreaterThan(0);
  const before = moved.__looks.filter((l) => l.t < first).at(-1)!;
  expect(going.at(-1)!.chatBox.h).toBeGreaterThan(before.chatBox.h + 20);
  // as the pointer went, each frame larger than its pane, covering it, clipped to it: nothing of the pane but the panel
  for (const l of going) {
    expect(covers(l.chat, l.chatBox) && covers(l.note, l.noteBox), JSON.stringify(l)).toBe(true);
    expect(l.chat.h).toBeGreaterThan(l.chatBox.h);
    expect(l.clip).toBe("clip");
  }
  // ... its size the same throughout: no frame resized as the pointer moved (the page waits for a frame resized)
  for (const f of [during.chat, during.note]) expect(f.resized.filter((t) => t > first && t <= last)).toEqual([]);
  // ... and each panel laid out to its pane at sizes between, where its pane shows it: at each of its frames as the
  // pointer went, its root as large as its pane was at some frame of the page's then, and at the pane's place on the
  // screen (the frame's place, and the root's in it) -- one of the pane's sizes as the page drew it, not the clocks of
  // two documents compared (WebKit's frames' differ)
  const shown = (name: string, s: number[][], which: "chat" | "note") => {
    const at = s.filter(([t]) => t > first && t <= last + 40),
      pane = moved.__looks.filter((l) => l.t > first - 40);
    expect(at.length, name).toBeGreaterThan(0);
    for (const [t, , , rx, ry, rw, rh] of at) {
      const fits = pane.some((l) => {
        const f = l[which],
          b = l[which === "chat" ? "chatBox" : "noteBox"];
        return near(rh, b.h, 1.5) && near(rw, b.w, 1.5) && near(f.x + rx, b.x, 1.5) && near(f.y + ry, b.y, 1.5);
      });
      expect(fits, `${name} at ${Math.round(t - first)} ms: its root ${rw} x ${rh} at ${rx}, ${ry}`).toBe(true);
    }
    expect(new Set(at.map((v) => Math.round(v[6]))).size, name).toBeGreaterThanOrEqual(3);
  };
  shown("Chat", during.chat.sizes, "chat");
  shown("the Notepad", during.note.sizes, "note");
  // let go: each frame as large as its pane again, its panel laid out as it lays itself out (told nothing of the kind)
  const end = (await looks(page)).__looks.at(-1)!;
  expect(fills(end.chat, end.chatBox), JSON.stringify(end)).toBe(true);
  expect(fills(end.note, end.noteBox), JSON.stringify(end)).toBe(true);
  for (const [f, r] of [
    [chat, end.chat],
    [note, end.note],
  ] as const) {
    const now = (await sizesOf(f)).sizes.at(-1)!;
    expect(near(now[1], r.w) && near(now[2], r.h), JSON.stringify([now, r])).toBe(true);
    expect(await f.locator(":root").evaluate((h) => (h as HTMLElement).style.cssText)).not.toMatch(
      /width|height|margin/,
    );
  }
});
