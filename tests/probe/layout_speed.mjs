// layout_speed.py's driver: each side's page in Chrome, a round of each in turn, each round a browser of its own (nothing
// kept from the round before). Every document is given a watcher before its own script (an init script, which runs in
// every frame): one clock for all (performance.timeOrigin + now), each press's and each pointer move's own time (its
// event's timeStamp, the browser's: input waiting behind a busy main thread counts its wait), and -- in Chat's frame --
// each moment its conversation is drawn for an actor (#chat-list's data-sig, a turn there, nothing loading), and -- in
// the page -- each frame the page's own pane's width changes. Run from a checkout's frontend/compositor.
//
//   tab        a screen tab pressed (the two test actors each in a tab of its own) to the first frame of Chat's showing
//              the other actor's conversation                                         (from the press)
//   drag       the bar between two panes side by side dragged, each move of it to the first frame with the page's
//              own pane at its new width                                              (from the move)
//   heap       the page's own JS heap once settled, its two tabs and the panes drawn (MB; performance.memory)
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

const pw = createRequire(path.join(process.cwd(), "package.json"))(
  "@playwright/test",
);
const SIDES = JSON.parse(process.env.SIDES);
const { OUT } = process.env;
const ROUNDS = Number(process.env.ROUNDS || 9);
const SWITCHES = Number(process.env.SWITCHES || 6);
const MOVES = Number(process.env.MOVES || 12);
const browser = await pw.chromium.launch({ channel: "chrome" });
const BESIDE = process.platform === "darwin" ? "Meta" : "Control";

const WATCH = () => {
  const now = () => performance.timeOrigin + performance.now();
  const T = (window.__L = { presses: [], moves: [], drawn: [], widths: [] });
  addEventListener(
    "pointerdown",
    (ev) => T.presses.push(performance.timeOrigin + ev.timeStamp),
    true,
  );
  addEventListener(
    "pointermove",
    (ev) => T.moves.push(performance.timeOrigin + ev.timeStamp),
    true,
  );
  let was = null,
    width = null;
  const look = () => {
    const main = document.querySelector("#main");
    const f = main && main.querySelector("#chat-list.files");
    const k =
      f &&
      f.querySelector(".fl-turn.on, .fl-hello") &&
      !main.textContent.includes("Loading…")
        ? decodeURIComponent(f.dataset.sig || "")
        : null;
    if (k !== was) {
      was = k;
      if (k && window !== window.top) T.drawn.push({ key: k, at: now() });
    }
    if (window === window.top) {
      const here = document.getElementById("pane-here");
      const w = here ? here.getBoundingClientRect().width : null;
      if (w !== width) {
        width = w;
        T.widths.push({ w, at: now() });
      }
    }
    requestAnimationFrame(look);
  };
  requestAnimationFrame(look);
};

const median = (xs) => {
  const s = xs.filter((x) => typeof x === "number").sort((a, b) => a - b);
  return s.length ? s[Math.floor(s.length / 2)] : null;
};
const p90 = (xs) => {
  const s = xs.filter((x) => typeof x === "number").sort((a, b) => a - b);
  return s.length
    ? s[Math.min(s.length - 1, Math.floor(s.length * 0.9))]
    : null;
};

/** The page's own pane's frame: Chat's panel in #pane-here. */
const chatFrame = (page) =>
  page
    .frames()
    .find(
      (f) =>
        f !== page.mainFrame() &&
        f.parentFrame() === page.mainFrame() &&
        /[?&]host=/.test(f.url()) &&
        !/[?&](gatherer|instance|popup)=/.test(f.url()),
    );

/** When Chat's frame drew actor key `k` after `t0`: its moment, waited for (null: not within `ms`, 20 s). */
async function drawnAfter(page, k, t0, ms = 20000) {
  const end = Date.now() + ms;
  for (;;) {
    const f = chatFrame(page);
    const got = f
      ? await f
          .evaluate(
            ([k, t0]) =>
              window.__L.drawn.find((d) => d.at >= t0 && d.key === k),
            [k, t0],
          )
          .catch(() => null)
      : null;
    if (got) return got.at;
    if (Date.now() > end) return null;
    await new Promise((r) => setTimeout(r, 5));
  }
}

/** `click()`, made again (at most 3 times in all) till `took()` says it was taken; the last one's word thrown. */
async function taken(click, took) {
  for (let i = 0; ; i++) {
    await click();
    if (await took()) return;
    if (i === 2) throw new Error("a click not taken, three times");
    console.warn("a click not taken: made again");
  }
}

async function round(url) {
  const context = await browser.newContext({
    viewport: { width: 1400, height: 900 },
  });
  await context.addInitScript(WATCH);
  const page = await context.newPage();
  try {
    const home = await (await fetch(url + "api/home")).json();
    const g = home.gatherers.find((x) => x.agents.length >= 2);
    const [a, b] = g.agents.slice(0, 2);
    const key = (x) => `${g.name}\u0000${x.channel}`;
    await page.goto(url);
    const side = page.frameLocator("#slot-side iframe");
    const row = (x) =>
      side.locator(`#agents .agent[data-key="${g.name}/${x.channel}"]`).first();
    await row(a).waitFor({ timeout: 30000 });
    // b shown, a beside it (⌘/Ctrl-click: a pane of its own beside, in b's tab), the bar between them dragged
    // (each click made again if it was not taken: one made as the Sidebar's rows are first drawn can come before its
    // frame takes input -- the page's own <iframe> gets it, not the row -- the page then showing the actor it opened on)
    await taken(
      () => row(b).click(),
      async () => (await drawnAfter(page, key(b), 0, 3000)) !== null,
    );
    await taken(
      () => row(a).click({ modifiers: [BESIDE] }),
      () =>
        page
          .locator("#panes > .pane")
          .nth(1)
          .waitFor({ timeout: 3000 })
          .then(() => true, () => false),
    );
    await page.waitForTimeout(800);
    const bars = await page
      .locator(".lay-bars > .lay-bar")
      .evaluateAll((es) =>
        es
          .map((e) => e.getBoundingClientRect().toJSON())
          .filter((r) => r.height > r.width && r.height > 100),
      );
    const drag = [];
    if (bars.length) {
      const r = bars[0];
      const x0 = r.x + r.width / 2,
        y0 = r.y + r.height / 2;
      await page.mouse.move(x0, y0);
      await page.mouse.down();
      for (let i = 1; i <= MOVES; i++) {
        const n = await page.evaluate(() => [
          window.__L.moves.length,
          window.__L.widths.length,
        ]);
        await page.mouse.move(x0 - 8 * i, y0);
        await page.waitForTimeout(80);
        const got = await page.evaluate(([m, w]) => {
          const t = window.__L.moves[m];
          const c = window.__L.widths.slice(w).find((x) => x.at >= t);
          return t !== undefined && c ? c.at - t : null;
        }, n);
        drag.push(got);
      }
      await page.mouse.up();
    }
    // the pane beside closed (its ×, in its Chat's head), then a in a tab of its own: two tabs, switched between (the
    // click made again if it was not taken: a frame beside a bar takes its pane's size again as the drag ends --
    // larger while it went: features/layout/stretch.ts -- and a click placed as Chat's page is laid out anew in it can
    // miss its ×)
    const beside = page.locator("#panes > .pane").nth(1);
    await taken(
      () =>
        beside.frameLocator("iframe.app-frame").locator(".pane-close").click(),
      () =>
        beside
          .waitFor({ state: "detached", timeout: 3000 })
          .then(() => true, () => false),
    );
    await row(a).click();
    await drawnAfter(page, key(a), 0);
    await page.waitForTimeout(800);
    const tabs = page.locator(".lay-tabs:visible .lay-tab");
    const tab = [];
    if ((await tabs.count()) === 2)
      for (let i = 0; i < SWITCHES; i++) {
        const to = i % 2 ? a : b; // (a's tab shown: b's first)
        const presses = await page.evaluate(() => window.__L.presses.length);
        await tabs.nth(i % 2 ? 1 : 0).click();
        const t0 = await page.evaluate((n) => window.__L.presses[n], presses);
        const at = await drawnAfter(page, key(to), t0);
        tab.push(at === null || t0 === undefined ? null : at - t0);
        await page.waitForTimeout(300);
      }
    else
      console.warn(
        `${url}: ${await tabs.count()} tabs, not 2: no tab switched`,
      );
    await page.waitForTimeout(1500);
    const heap = await page.evaluate(() =>
      performance.memory ? performance.memory.usedJSHeapSize / 2 ** 20 : null,
    );
    return { tab, drag, heap };
  } finally {
    await context.close();
  }
}

const result = {};
for (const name of Object.keys(SIDES))
  result[name] = { tab: [], drag: [], heap: [] };
for (let i = 0; i < ROUNDS; i++)
  for (const [name, url] of Object.entries(SIDES)) {
    const r = await round(url);
    result[name].tab.push(...r.tab);
    result[name].drag.push(...r.drag);
    result[name].heap.push(r.heap);
    console.log(
      `round ${i + 1} ${name}: tab ${median(r.tab)?.toFixed(1)} drag ${median(r.drag)?.toFixed(1)} heap ${r.heap?.toFixed(1)}`,
    );
  }
await browser.close();
const summary = {};
for (const [name, r] of Object.entries(result))
  summary[name] = Object.fromEntries(
    Object.entries(r).map(([k, xs]) => [
      k,
      {
        median: median(xs),
        p90: p90(xs),
        n: xs.filter((x) => typeof x === "number").length,
      },
    ]),
  );
fs.writeFileSync(OUT, JSON.stringify({ summary, result }, null, 1));
for (const [name, s] of Object.entries(summary))
  console.log(
    `${name}: ` +
      Object.entries(s)
        .map(
          ([k, v]) =>
            `${k} ${v.median?.toFixed(1)} (${v.p90?.toFixed(1)}) n=${v.n}`,
        )
        .join(", "),
  );
