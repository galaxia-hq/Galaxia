// chat_speed.py's driver: the dashboard's page in Chrome, each measure taken in the page itself (its clock), a frame of
// the page's WebSockets timed as it goes out or comes in (an init script wraps WebSocket: the page's stream, /api/ws, and
// its own connection, /_galaxia/ws, alike). Run from a checkout's frontend/compositor (its Playwright).
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

const { chromium } = createRequire(path.join(process.cwd(), "package.json"))("@playwright/test");
const { DASH, SID, ACTORS, OUT, WHICH } = process.env;
const [A, B] = ACTORS.split(",");
const ROUNDS = Number(process.env.ROUNDS || 7);
const key = (c) => `g\u0000${c}`;

const browser = await chromium.launch({ channel: "chrome" });
const context = await browser.newContext({ viewport: { width: 1400, height: 900 } });
await context.addInitScript(() => {
  const frames = (window.__frames = []);
  const Orig = window.WebSocket;
  window.WebSocket = class extends Orig {
    constructor(...args) {
      super(...args);
      this.addEventListener("message", (e) => {
        if (typeof e.data === "string") frames.push({ at: performance.now(), dir: "in", data: e.data });
      });
    }
    send(d) {
      if (typeof d === "string") frames.push({ at: performance.now(), dir: "out", data: d });
      return super.send(d);
    }
  };
});
const page = await context.newPage();

/** In the page: `fn` run, then the time (ms) until `drawn()` holds, looked at each frame. */
const timed = (fn, drawn, arg) =>
  page.evaluate(
    async ({ fn, drawn, arg }) => {
      const act = new Function("arg", fn),
        holds = new Function("arg", drawn);
      const t0 = performance.now();
      act(arg);
      for (;;) {
        if (holds(arg)) return performance.now() - t0;
        await new Promise((r) => requestAnimationFrame(r));
        if (performance.now() - t0 > 20000) return null;
      }
    },
    { fn, drawn, arg },
  );

// an actor's conversation drawn: its frame on the page, its latest turn there, nothing loading
const DRAWN = `const f = document.querySelector('#main #chat-list[data-sig="' + encodeURIComponent(arg) + '"]');
  return !!f && !!f.querySelector('.fl-turn.on') && !document.querySelector('#main').textContent.includes('Loading…');`;
const ANY_DRAWN = `const f = document.querySelector('#main #chat-list.files');
  return !!f && !!f.querySelector('.fl-turn.on, .fl-hello') && !document.querySelector('#main').textContent.includes('Loading…');`;
async function load() {
  await page.goto(DASH);
  await page.waitForFunction(new Function(ANY_DRAWN), null, { timeout: 30000, polling: "raf" });
  return page.evaluate(() => performance.now());
}

const results = { which: WHICH, firstOpen: [], switchNew: [], switchKept: [], sentShown: [], sentInView: [], esc: [] };
const names = await (await fetch(`${DASH}/api/home`)).json().then((h) => {
  const g = h.gatherers.find((x) => x.name === "g");
  return Object.fromEntries(g.agents.map((a) => [a.channel, (a.name && a.name.text) || a.channel]));
});

for (let i = 0; i < ROUNDS; i++) {
  results.firstOpen.push(await load());
  await page.waitForTimeout(800);
  // the actor shown first, and the other: switched to it, not shown on this page before -- then back, and to it again
  const shown = await page.evaluate(() => decodeURIComponent(document.querySelector("#main #chat-list.files").dataset.sig));
  const other = [A, B, SID].map(key).find((k) => k !== shown && k !== key(SID));
  for (const [to, list] of [
    [other, results.switchNew],
    [shown, results.switchKept],
    [other, results.switchKept],
  ]) {
    const c = to.split("\u0000")[1];
    await page.locator("#agents .agent", { hasText: names[c] }).first().evaluate((n) => (window.__probeRow = n));
    list.push(await timed("(window.__probeRow.querySelector('.a-main') || window.__probeRow).click();", DRAWN, to));
    await page.waitForTimeout(500);
  }
  // a message sent to the session of its own (its terminal open): Enter to it drawn, and to the server's view having it
  await page.locator("#agents .agent", { hasText: names[SID] || SID.slice(0, 8) }).first().evaluate((n) => (window.__probeRow = n));
  await timed("(window.__probeRow.querySelector('.a-main') || window.__probeRow).click();", ANY_DRAWN, null);
  await page.waitForTimeout(500);
  const word = `probe-${Date.now()}-${i}`;
  await page.locator("#composer-text").fill(word);
  const sent = await page.evaluate(async (word) => {
    const box = document.querySelector("#composer-text");
    const t0 = performance.now();
    box.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true }));
    let shown = null,
      inView = null;
    for (;;) {
      const now = performance.now();
      if (shown === null && document.querySelector("#main .fl-talk")?.textContent.includes(word)) shown = now - t0;
      if (inView === null) {
        const f = window.__frames.find((x) => x.dir === "in" && x.at >= t0 && x.data.includes(word));
        if (f) inView = f.at - t0;
      }
      if ((shown !== null && inView !== null) || now - t0 > 15000) break;
      await new Promise((r) => requestAnimationFrame(r));
    }
    return { shown, inView };
  }, word);
  results.sentShown.push(sent.shown);
  results.sentInView.push(sent.inView);
  await page.waitForTimeout(300);
  // Esc, the actor at work as the page has it (a message just sent into its terminal): the key to the dashboard's answer
  const word2 = `esc-${Date.now()}-${i}`;
  await page.locator("#composer-text").fill(word2);
  const esc = await page.evaluate(async (word) => {
    const box = document.querySelector("#composer-text");
    box.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true }));
    await new Promise((r) => setTimeout(r, 30));
    const t0 = performance.now();
    document.activeElement.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true }));
    for (;;) {
      const out = window.__frames.find((x) => x.dir === "out" && x.at >= t0 && x.data.includes('"agents.interrupt"'));
      if (out) {
        const id = JSON.parse(out.data).id;
        const back = window.__frames.find((x) => x.dir === "in" && x.at >= out.at && x.data.startsWith(`{"reply":${id},`));
        if (back) return back.at - t0;
      }
      if (performance.now() - t0 > 5000) return null;
      await new Promise((r) => setTimeout(r, 1));
    }
  }, word2);
  results.esc.push(esc);
  await page.waitForTimeout(1200);
}

const stat = (xs) => {
  const v = xs.filter((x) => typeof x === "number").sort((a, b) => a - b);
  return v.length ? { n: v.length, median: +v[Math.floor(v.length / 2)].toFixed(1), max: +v[v.length - 1].toFixed(1) } : null;
};
const summary = Object.fromEntries(Object.entries(results).map(([k, v]) => [k, Array.isArray(v) ? stat(v) : v]));
fs.writeFileSync(OUT, JSON.stringify({ summary, results }, null, 1));
console.log(JSON.stringify(summary, null, 1));
await browser.close();
