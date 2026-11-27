// chat_long_speed.py's driver: the dashboard's page in Chrome, the long session's pane drawn by Chat's panel in a frame
// of its own. Each moment taken on a clock every frame shares (performance.timeOrigin + now): an init script, run in
// every frame, notes each moment a frame's conversation is drawn for an actor (its #chat-list's data-sig, its latest
// turn there, nothing loading), the turns on its page (#fl-turn-N, a stub's "Loading…" apart), and the size of each
// WebSocket frame that came carrying turns. Run from a checkout's frontend/compositor (its Playwright).
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

const { chromium } = createRequire(path.join(process.cwd(), "package.json"))("@playwright/test");
const { DASH, CHANNEL, GROUP, OUT, WHICH, EVENTS, TURNS } = process.env;
const ROUNDS = Number(process.env.ROUNDS || 3);
const KEY = `${GROUP}\u0000${CHANNEL}`;

const browser = await chromium.launch({ channel: "chrome" });
const context = await browser.newContext({ viewport: { width: 1400, height: 900 } });
await context.addInitScript(() => {
  const now = () => performance.timeOrigin + performance.now();
  window.__now = now;
  const came = (window.__came = []);
  const Orig = window.WebSocket;
  window.WebSocket = class extends Orig {
    constructor(...args) {
      super(...args);
      this.addEventListener("message", (e) => {
        if (typeof e.data === "string" && e.data.includes('"turns"')) came.push({ at: now(), bytes: e.data.length });
      });
    }
  };
  const drawn = (window.__drawn = []);
  let was = null;
  const look = () => {
    const f = document.querySelector("#chat-list.files");
    const k =
      f && f.querySelector(".fl-turn.on, .fl-hello") && !f.textContent.includes("Loading…")
        ? decodeURIComponent(f.dataset.sig || "")
        : null;
    if (k !== was) {
      was = k;
      if (k) drawn.push({ key: k, at: now() });
    }
    requestAnimationFrame(look);
  };
  requestAnimationFrame(look);
});
const page = await context.newPage();
const chats = (pg = page) => pg.frames().filter((f) => f !== page.mainFrame() && /[?&]host=/.test(f.url()) && !/popup=1/.test(f.url()));

/** The moments frames drew the long session's conversation after `t0`, waited for until `n` frames have: [at]. */
async function drawnIn(n, t0, wait = 300000, pg = page) {
  const end = Date.now() + wait;
  for (;;) {
    const got = [];
    for (const f of chats(pg)) {
      const at = await f
        .evaluate(([k, t0]) => window.__drawn.find((d) => d.at >= t0 && d.key === k)?.at ?? null, [KEY, t0])
        .catch(() => null);
      if (at !== null) got.push(at);
    }
    if (got.length >= n || Date.now() > end) return got.sort();
    await new Promise((r) => setTimeout(r, 5));
  }
}
const cameSince = async (t0) => {
  let bytes = 0;
  for (const f of chats()) bytes += await f.evaluate((t0) => window.__came.filter((c) => c.at >= t0).reduce((s, c) => s + c.bytes, 0), t0).catch(() => 0);
  return bytes;
};

async function rowOf() {
  for (const f of [page.mainFrame(), ...page.frames()]) {
    const row = f.locator(`[data-key="${GROUP}/${CHANNEL}"]`).first();
    if (await row.count().catch(() => 0)) return row;
  }
  return null;
}
async function waitRow() {
  const end = Date.now() + 600000; // (the home's first read of a big one is long)
  for (;;) {
    const r = await rowOf();
    if (r || Date.now() > end) return r;
    await page.waitForTimeout(100);
  }
}

/** A pull up past the top of the conversation in frame `f`: the wheel there, at its top, until a turn above the first
 * drawn is drawn (not loading): the time from the wheel that pulled it, and its number. */
async function pull(f) {
  const before = await f.evaluate(() => {
    const talk = document.querySelector(".fl-talk");
    talk.scrollTop = 0;
    const ns = [...talk.querySelectorAll("[id^=fl-turn-]")].filter((n) => !n.textContent.startsWith("Loading…")).map((n) => Number(n.id.slice(8)));
    return Math.min(...ns);
  });
  const el = await f.frameElement();
  const box = await el.boundingBox();
  const talk = await f.evaluate(() => {
    const r = document.querySelector(".fl-talk").getBoundingClientRect();
    return { x: r.x + r.width / 2, y: r.y + 60 };
  });
  await page.mouse.move(box.x + talk.x, box.y + talk.y);
  await page.mouse.wheel(0, -40);
  await page.waitForTimeout(400);
  const t0 = await f.evaluate(() => window.__now());
  for (let i = 0; i < 4; i++) await page.mouse.wheel(0, -100);
  const end = Date.now() + 30000;
  for (;;) {
    const got = await f.evaluate((before) => {
      const ns = [...document.querySelectorAll("[id^=fl-turn-]")]
        .filter((n) => !n.textContent.startsWith("Loading…"))
        .map((n) => Number(n.id.slice(8)));
      const first = Math.min(...ns);
      return first < before ? { first, at: window.__now() } : null;
    }, before);
    if (got) return { ms: Math.round(got.at - t0), first: got.first, from: before };
    if (Date.now() > end) return { ms: null, from: before };
    await page.waitForTimeout(5);
  }
}

const r = { which: WHICH, events: Number(EVENTS), turns: Number(TURNS), firstOpen: [], reload: [], secondPage: [], pulls: [], bytes: {} };
for (let i = 0; i < ROUNDS; i++) {
  await page.goto(DASH);
  const row = await waitRow();
  if (!row) throw new Error("no row of the long session in the list");
  const t0 = await page.evaluate(() => window.__now());
  await row.click();
  const [at] = await drawnIn(1, t0);
  r.firstOpen.push(at ? Math.round(at - t0) : null);
  if (i === 0) r.bytes.firstOpen = await cameSince(t0);
  await page.waitForTimeout(1500);
  // the page loaded again, the pane open
  await page.reload();
  const origin = await page.evaluate(() => performance.timeOrigin);
  const [again] = await drawnIn(1, origin);
  r.reload.push(again ? Math.round(again - origin) : null);
  if (i === 0) r.bytes.reload = await cameSince(origin);
  await page.waitForTimeout(1500);
  // a second page, its pane of it open too (the layout the server keeps)
  const p2 = await context.newPage();
  await p2.goto(DASH);
  const o2 = await p2.evaluate(() => performance.timeOrigin);
  const [two] = await drawnIn(1, o2, 300000, p2);
  r.secondPage.push(two ? Math.round(two - o2) : null);
  await p2.close();
  await page.waitForTimeout(1000);
  fs.writeFileSync(OUT, JSON.stringify(r, null, 1)); // (kept as it goes)
  // pulls up past the top, past the latest turns the view has: in the frame showing its conversation
  if (i === 0) {
    let f = null;
    for (const c of chats()) if (await c.evaluate(() => !!document.querySelector(".fl-talk")).catch(() => false)) f = c;
    for (let k = 0; f && k < 8; k++) r.pulls.push(await pull(f).catch((e) => ({ ms: null, error: String(e).slice(0, 200) })));
  }
}
await browser.close();
fs.writeFileSync(OUT, JSON.stringify(r, null, 1));
console.log(JSON.stringify(r));
