// launcher_speed.py's driver: a new tab's page on two dashboards in Chrome, a round of each in turn, each round in a
// browser context of its own (no tabs kept from the round before). Run from frontend/compositor (its Playwright).
//
// Every document -- the page's, and the Launcher's frame's where the new tab's page is one -- is given a watcher before
// its own script (an init script): the times (performance.timeOrigin + now(), one time line for every document) of
// each press and Enter in it, of each moment its new tab's box comes to be in focus with its line drawn, of each change
// of what the "In" chip says, and, in the page, of an app's panel or an actor's pane coming to be shown in the tab.
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

const { chromium } = createRequire(path.join(process.cwd(), "package.json"))(
  "@playwright/test",
);

const { BEFORE, AFTER, OUT } = process.env;
const ROUNDS = Number(process.env.ROUNDS || 9);
const CLAUDE = "Parser fixes",
  GATHERER = "demo";
// how long the page is left to settle before each press (a tab shown, an actor's pane drawn: its own work, which a
// press made meanwhile waits behind -- what is measured here is the new tab's page, not that)
const SETTLE = 1000;
const browser = await chromium.launch({ channel: "chrome" });

const WATCH = () => {
  const abs = () => performance.timeOrigin + performance.now();
  const w = (window.__w = {
    downs: [],
    enters: [],
    ready: [],
    says: [],
    app: [],
    pane: [],
  });
  addEventListener("pointerdown", () => w.downs.push(abs()), true);
  addEventListener(
    "keydown",
    (e) => e.key === "Enter" && w.enters.push(abs()),
    true,
  );
  let ready = false,
    said = null,
    app = false,
    pane = false;
  const seen = (el) => !!el && el.offsetParent !== null;
  const look = () => {
    const box = document.querySelector("textarea.nt-text"),
      chip = document.querySelector('.nt-chip[data-pop="nt:in"] .val');
    const now =
      seen(box) &&
      document.activeElement === box &&
      document.hasFocus() &&
      !!chip?.textContent;
    if (now && !ready) w.ready.push(abs());
    ready = now;
    const says = chip ? chip.textContent : null;
    if (says !== said) w.says.push([abs(), (said = says)]);
    const a = seen(
      document.querySelector("#top-row > .app-pane[data-app=notepad]"),
    );
    if (a && !app) w.app.push(abs());
    app = a;
    const empty = document.querySelector(".work > .lay-empty");
    const p =
      !!empty && empty.hidden && seen(document.getElementById("pane-here"));
    if (p && !pane) w.pane.push(abs());
    pane = p;
    requestAnimationFrame(look);
  };
  requestAnimationFrame(look);
};

/** The document the new tab's page is drawn in: the Launcher's frame, else the page itself. */
async function newTabDoc(page) {
  for (let i = 0; i < 100; i++) {
    const el = await page.$(
      ".work > .lay-empty.slotted > .app-pane[data-app=launcher] iframe",
    );
    const f = el && (await el.contentFrame());
    if (f) return f;
    if (await page.$(".work > .lay-empty.nt textarea.nt-text")) return page;
    await page.waitForTimeout(20);
  }
  throw new Error("no new tab's page");
}
const w = (doc) => doc.evaluate(() => window.__w);
/** The first time in `list` after `t0`. */
const after = (list, t0) => list.find((t) => t > t0);
async function waitFor(doc, kind, t0, what = (x) => x) {
  for (let i = 0; i < 600; i++) {
    const got = (await w(doc))[kind].map(what).filter((t) => t !== null);
    const t = after(got, t0);
    if (t !== undefined) return t;
    await new Promise((r) => setTimeout(r, 25));
  }
  throw new Error(`${kind}: not after ${t0}`);
}

async function round(url) {
  const context = await browser.newContext({
    viewport: { width: 1300, height: 900 },
  });
  await context.addInitScript(WATCH);
  const page = await context.newPage();
  const got = {};
  try {
    await page.goto(url);
    await page.locator("#agents .agent", { hasText: CLAUDE }).click();
    await page.locator("#pane-here").waitFor();
    await page.waitForTimeout(SETTLE);
    // a new tab, the first since the page loaded
    let t0 = Date.now();
    await page.locator(".lay-tab-add").click();
    t0 = after((await w(page)).downs, t0 - 1000);
    let doc = await newTabDoc(page);
    got.first_open = (await waitFor(doc, "ready", t0)) - t0;
    // an update arriving: the group's title, changed by the server, said by its "In" chip
    const title = `Demo ${Math.random().toString(36).slice(2, 7)}`;
    await page.waitForTimeout(SETTLE);
    t0 = Date.now();
    await fetch(url + "api/title", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Origin: url.replace(/\/$/, ""),
      },
      body: JSON.stringify({ gatherer: GATHERER, title }),
    });
    got.update =
      (await waitFor(doc, "says", t0, ([t, s]) => (s === title ? t : null))) -
      t0;
    await fetch(url + "api/title", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Origin: url.replace(/\/$/, ""),
      },
      body: JSON.stringify({ gatherer: GATHERER, title: "" }),
    });
    // an app opened from it, shown in the tab
    await page.waitForTimeout(SETTLE);
    let p0 = Date.now();
    await doc.locator(".nt-app", { hasText: "Notepad" }).click();
    p0 = after((await w(doc)).downs, p0 - 1000);
    got.app_opened = (await waitFor(page, "app", p0)) - p0;
    // a new tab again, later: the first tab shown, then "+"
    await page.locator(".lay-tabs:visible .lay-tab").first().click();
    await page.locator("#pane-here").waitFor();
    await page.waitForTimeout(SETTLE);
    t0 = Date.now();
    await page.locator(".lay-tab-add").click();
    t0 = after((await w(page)).downs, t0 - 1000);
    doc = await newTabDoc(page);
    got.open_again = (await waitFor(doc, "ready", t0)) - t0;
    // Enter: a new actor started, the tab showing it
    await doc.locator("textarea.nt-text").fill("hello");
    await page.waitForTimeout(SETTLE);
    let e0 = Date.now();
    await doc.locator("textarea.nt-text").press("Enter");
    e0 = after((await w(doc)).enters, e0 - 1000);
    got.started = (await waitFor(page, "pane", e0)) - e0;
  } catch (e) {
    const state = await page.evaluate(() => ({
      empty: document.querySelector(".work > .lay-empty")?.hidden,
      here: !!document.getElementById("pane-here")?.offsetParent,
      tabs: [
        ...document.querySelectorAll(".lay-tabs:not([hidden]) .lay-tab"),
      ].map((t) => `${t.textContent}:${t.getAttribute("aria-selected")}`),
    }));
    throw new Error(`${e.message} (${JSON.stringify({ got, state })})`);
  } finally {
    await context.close();
  }
  return got;
}

const res = { before: [], after: [] };
await round(BEFORE); // (each warmed: its first build of what it reads)
await round(AFTER);
for (let i = 0; i < ROUNDS; i++) {
  for (const [side, url] of i % 2
    ? [
        ["after", AFTER],
        ["before", BEFORE],
      ]
    : [
        ["before", BEFORE],
        ["after", AFTER],
      ]) {
    try {
      res[side].push(await round(url));
    } catch (e) {
      console.error(`${side} round ${i}: ${e.message}`);
    }
  }
}
await browser.close();
const stats = (xs) => {
  const s = [...xs].sort((a, b) => a - b);
  const q = (p) => s[Math.min(s.length - 1, Math.floor(p * s.length))];
  return {
    n: s.length,
    median: Math.round(q(0.5) * 10) / 10,
    p90: Math.round(q(0.9) * 10) / 10,
  };
};
const summary = {};
for (const side of ["before", "after"])
  for (const k of [
    "first_open",
    "open_again",
    "update",
    "app_opened",
    "started",
  ])
    (summary[k] ||= {})[side] = stats(
      res[side].map((r) => r[k]).filter((x) => typeof x === "number"),
    );
fs.writeFileSync(OUT, JSON.stringify({ summary, rounds: res }, null, 2));
console.log(JSON.stringify(summary, null, 2));
