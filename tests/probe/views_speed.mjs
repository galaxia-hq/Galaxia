// views_speed.py's driver: the pane's views on two dashboards in Chrome, a round of each in turn. Run from
// frontend/compositor (its Playwright).
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

const { chromium } = createRequire(path.join(process.cwd(), "package.json"))("@playwright/test");

const { BEFORE, AFTER, OUT } = process.env;
const ROUNDS = Number(process.env.ROUNDS || 7);
const CLAUDE = "Parser fixes",
  CODEX = "Spawn one subagent";
const browser = await chromium.launch({ channel: "chrome" });

/** Each actor's latest user message, as History and Chat show it (its first words): what says its pane is drawn. */
async function latestAsks(url) {
  const home = await (await fetch(url + "api/home")).json();
  const out = {};
  for (const g of home.gatherers)
    for (const a of g.agents) {
      const o = await (
        await fetch(`${url}api/outline?gatherer=${encodeURIComponent(g.name)}&channel=${encodeURIComponent(a.channel)}`)
      ).json();
      const asks = o.events.filter((e) => e.type === "user_message" && e.text && e.text.trim());
      out[a.name || a.channel] = asks.length ? asks[asks.length - 1].text.trim().split("\n")[0].slice(0, 30) : "";
    }
  return out;
}

/** From a press on what `press` finds to the first frame where `shown()` (run in the page) holds: ms. */
async function timed(page, press, shown) {
  await page.evaluate((src) => {
    const test = new Function(`return (${src})()`);
    window.__t0 = null;
    window.__t1 = null;
    addEventListener("pointerdown", () => (window.__t0 ??= performance.now()), { capture: true, once: true });
    const look = () => {
      if (window.__t0 !== null && test()) window.__t1 = performance.now();
      else requestAnimationFrame(look);
    };
    requestAnimationFrame(look);
  }, shown.toString());
  await press();
  await page.waitForFunction(() => window.__t1 !== null, null, { timeout: 30000 });
  return page.evaluate(() => window.__t1 - window.__t0);
}

async function round(url, asks) {
  const page = await browser.newPage({ viewport: { width: 1300, height: 900 } });
  await page.goto(url);
  await page.locator("#agents .agent", { hasText: CLAUDE }).waitFor();
  await page.waitForTimeout(500); // (the page settled: its first draws over)
  const has = (text) => `() => (document.querySelector("#main")?.innerText || "").includes(${JSON.stringify(text)})`;
  const fn = (src) => new Function(`return ${src}`)();
  const row = (name) => () => page.locator("#agents .agent", { hasText: name }).click();
  const button = (name) => () => page.locator("#controls").getByRole("button", { name, exact: true }).click();
  const details = () => page.locator("#controls .details-btn").last().click();
  const more = (name) => () => page.locator(".drawer .more-views button", { hasText: name }).click();
  const got = {};
  got.open = await timed(page, row(CLAUDE), fn(has(asks[CLAUDE])));
  got.switch = await timed(page, row(CODEX), fn(has(asks[CODEX])));
  got.switchBack = await timed(page, row(CLAUDE), fn(has(asks[CLAUDE])));
  got.details = await timed(page, details, () => !!document.querySelector(".drawer #details-actor"));
  await details(); // closed
  got.history = await timed(page, button("History"), () => !!document.querySelector("#main .hist .h-row"));
  got.historySwitch = await timed(
    page,
    row(CODEX),
    fn(`() => !!document.querySelector("#main .hist .h-row") && (${has(asks[CODEX])})()`),
  );
  await row(CLAUDE)();
  await page.locator("#main .hist .h-row").first().waitFor();
  await details();
  got.transcript = await timed(page, more("Transcript"), () => !!document.querySelector("#main .chat-frame.term .body"));
  await details();
  got.messages = await timed(page, more("Messages"), () => !!document.querySelector("#main .chat-frame.ctx details.item"));
  await page.close();
  return got;
}

const urls = { before: BEFORE, after: AFTER };
const asks = await latestAsks(BEFORE);
const runs = { before: [], after: [] };
await round(BEFORE, asks); // (each warmed once: the first page load of a dashboard builds what it keeps)
await round(AFTER, asks);
for (let i = 0; i < ROUNDS; i++)
  for (const side of i % 2 ? ["after", "before"] : ["before", "after"]) runs[side].push(await round(urls[side], asks));
await browser.close();
const median = (a) => [...a].sort((x, y) => x - y)[Math.floor(a.length / 2)];
const summary = {};
for (const side of ["before", "after"])
  for (const k of Object.keys(runs[side][0])) (summary[k] ||= {})[side] = +median(runs[side].map((r) => r[k])).toFixed(1);
fs.writeFileSync(OUT, JSON.stringify({ asks, summary, runs }, null, 1));
console.log(JSON.stringify(summary, null, 1));
