// notify_speed.py's driver: what the reader feels of Notifications on dashboards side by side in Chrome, a round of
// each in turn -- the page's own pop-ups (features/notify, before step 6's switch) or Notifications' panel in the
// screen's corner (apps/notifications, after). Run from frontend/compositor (its Playwright).
//
//   open      the page loaded (its navigation's start) to Notifications ready to say something: the page's own, its first
//             home taken (the list drawn from it); the corner's panel, its first home taken (its body's data-ready)
//   notice    an app's notification sent (the page's POST /api/apps/notify) to the first frame that shows its pop-up:
//             the page's #pops, or the corner's box sized for it (its panel drawn, its height asked and given)
//   click     the pop-up pressed (pointerdown, in whichever document draws it) to the first frame of the page with the
//             app's panel shown -- the action's answer (notify.open: the panel shown, handed where it said)
//
// Times are each document's performance.timeOrigin + now(): one clock for the page and its frames.
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

const { chromium } = createRequire(path.join(process.cwd(), "package.json"))("@playwright/test");

const DASHBOARDS = (process.env.DASHBOARDS || "")
  .split(",")
  .filter(Boolean)
  .map((s) => {
    const [name, url] = s.split("=");
    return { name, url };
  });
const ROUNDS = Number(process.env.ROUNDS || 12);
const OUT = process.env.OUT;
const CODEX = "Spawn one subagent";
const GATHERER = "demo";
const browser = await chromium.launch({ channel: "chrome" });

const corner = (page) => page.locator("#slot-corner iframe");
const hasCorner = async (page) => (await corner(page).count()) > 0;

/** The corner's panel's document, once it is there. */
async function cornerFrame(page) {
  const h = await corner(page).elementHandle();
  return h && (await h.contentFrame());
}

/** Notepad's instance in the test home's group, opened once (its panel then put away). */
async function notepad(page) {
  const row = page.locator("#agents .gatherer-row").first();
  await row.hover();
  await row.locator("button.new-more").click();
  await page.locator(".row-menu[role=menu]").getByText("Notepad", { exact: true }).click();
  const pane = page.locator("#top-row > .app-pane[data-app=notepad]");
  await pane.frameLocator("iframe").locator("body[data-ready='1']").waitFor();
  const src = (await pane.locator("iframe").getAttribute("src")) || "";
  return new URL(src).searchParams.get("instance") || "";
}

async function round(d, instance, n) {
  const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });
  const out = {};
  await page.addInitScript(() => {
    if (window !== window.top) return;
    const look = () => {
      if (document.querySelector("#agents .agent")) window.__firstHome = performance.now();
      else requestAnimationFrame(look);
    };
    requestAnimationFrame(look);
  });
  await page.goto(d.url);
  await page.locator("#agents").getByText(GATHERER).first().waitFor();
  // open: the page's start to Notifications ready
  if (await hasCorner(page)) {
    await page.locator("#slot-corner iframe").waitFor({ state: "attached" });
    const f = await cornerFrame(page);
    await f.waitForSelector("body[data-ready='1']", { state: "attached" });
    const ready = await f.evaluate(() => Number(document.body.dataset.readyAt));
    out.open = ready - (await page.evaluate(() => performance.timeOrigin));
  } else {
    // (the list drawn from the first home: what the page's own notify took as its first)
    await page.waitForFunction(() => window.__firstHome !== undefined);
    out.open = await page.evaluate(() => window.__firstHome);
  }
  // another task shown: Notepad's panel out of sight, so what it sends pops up
  if (!instance.id) instance.id = await notepad(page);
  await page.locator("#agents .agent", { hasText: CODEX }).first().click();
  await page.waitForTimeout(300);
  // notice: sent to drawn
  const title = `Probe ${d.name} ${n}`;
  const withCorner = await hasCorner(page);
  out.notice = await page.evaluate(
    async ({ title, instance, gatherer, withCorner }) => {
      const now = () => performance.timeOrigin + performance.now();
      const drawn = () => {
        if (!withCorner) return [...document.querySelectorAll("#pops .pop")].some((p) => p.textContent.includes(title));
        const box = document.getElementById("slot-corner");
        return !!box && !box.hidden && box.getBoundingClientRect().height > 20;
      };
      const t0 = now();
      const shown = new Promise((done) => {
        const look = () => (drawn() ? done(now()) : requestAnimationFrame(look));
        requestAnimationFrame(look);
      });
      await fetch("/api/apps/notify", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ app: "notepad", gatherer, instance, title, show: ["ag"] }),
      });
      return (await shown) - t0;
    },
    { title, instance: instance.id, gatherer: GATHERER, withCorner },
  );
  // click: the pop-up pressed to the app's panel shown
  const where = withCorner ? await cornerFrame(page) : page.mainFrame();
  await where.waitForSelector(".pop .pop-open", { state: "visible" });
  await where.evaluate(() => {
    addEventListener("pointerdown", () => (window.__pressed ??= performance.timeOrigin + performance.now()), {
      capture: true,
      once: true,
    });
  });
  await page.evaluate(() => {
    window.__panelAt = null;
    const look = () => {
      const p = document.querySelector("#top-row > .app-pane[data-app=notepad]:not([hidden])");
      if (p && p.getBoundingClientRect().width > 0) window.__panelAt = performance.timeOrigin + performance.now();
      else requestAnimationFrame(look);
    };
    requestAnimationFrame(look);
  });
  if (withCorner) await page.frameLocator("#slot-corner iframe").locator(".pop .pop-open").first().click();
  else await page.locator("#pops .pop .pop-open").first().click();
  await page.waitForFunction(() => window.__panelAt !== null, null, { timeout: 30000 });
  const pressed = await where.evaluate(() => window.__pressed);
  out.click = (await page.evaluate(() => window.__panelAt)) - pressed;
  if (withCorner) {
    const f = await cornerFrame(page);
    out.heap = await f.evaluate(() => (performance.memory ? performance.memory.usedJSHeapSize : null));
  }
  await page.close();
  return out;
}

const med = (xs) => {
  const s = xs.filter((x) => typeof x === "number").sort((a, b) => a - b);
  return s.length ? s[Math.floor(s.length / 2)] : null;
};
const p90 = (xs) => {
  const s = xs.filter((x) => typeof x === "number").sort((a, b) => a - b);
  return s.length ? s[Math.min(s.length - 1, Math.floor(s.length * 0.9))] : null;
};

const results = Object.fromEntries(DASHBOARDS.map((d) => [d.name, []]));
const instances = Object.fromEntries(DASHBOARDS.map((d) => [d.name, { id: "" }]));
for (let i = 0; i < ROUNDS; i++)
  for (const d of DASHBOARDS) {
    try {
      results[d.name].push(await round(d, instances[d.name], i));
    } catch (e) {
      console.error(`${d.name} round ${i}: ${e.message}`);
    }
  }
const summary = {};
for (const [name, rs] of Object.entries(results)) {
  summary[name] = {};
  for (const k of ["open", "notice", "click", "heap"]) {
    const xs = rs.map((r) => r[k]);
    if (xs.some((x) => typeof x === "number"))
      summary[name][k] = { median: med(xs), p90: p90(xs), n: xs.filter((x) => typeof x === "number").length };
  }
}
console.log(JSON.stringify(summary, null, 1));
if (OUT) fs.writeFileSync(OUT, JSON.stringify({ summary, results }, null, 1));
await browser.close();
