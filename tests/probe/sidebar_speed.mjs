// sidebar_speed.py's driver: the list of actors on two dashboards in Chrome, a round of each in turn, from a fresh page
// load -- drawn by the page itself (#agents, #rail, #actor-card) or by the Sidebar's panel in the side slot's frame (its
// hover card a popup of its own), whichever the page has. Each measure taken where it draws, on a clock every document
// shares (performance.timeOrigin + now: the same moment in each): the press noted where it is made (its pointerdown),
// the first frame showing its answer where that is drawn. Run from a checkout's frontend/compositor (its Playwright).
//
//   first      the page opened (its navigation's start) to the list's rows drawn
//   pick       a row pressed to its actor's conversation drawn in its pane (Chat's frame)
//   pickRow    the same press to the row marked the one shown, where the list draws
//   update     a change of the home's arriving in a row: the actor saved (POST /api/saved, from the page) to its
//              bookmark filled; and unsaved (`updateBack`)
//   card       the pointer onto a row to its hover card drawn (the card's own wait, HOVER_WAIT 250 ms, in it), and
//              `cardNext`: from there onto the next row to the card saying that one (no wait)
//   fold       the list's fold button pressed to the rail's tiles drawn; `unfold`, the rail's to the list's rows again
//
// LONG=N: N actors more in the group (POST /api/sessions, never started) for a round of the long list after the
// others: `longFirst`, `longPick`, `longPickRow`, `longUpdate`. ONLY_FIRST=1: each round its first draw only.
//
// Each round's browser has what the first load kept (its localStorage), as one reloading the page has; FRESH=1: none.
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

const { chromium } = createRequire(path.join(process.cwd(), "package.json"))(
  "@playwright/test",
);

const { BEFORE, AFTER, OUT } = process.env;
// what each side's page is opened with (`?sidebar`: the list the Sidebar's, in its frame, where the page still has its
// own -- step 11 before its switch)
const QUERY = {
  [BEFORE]: process.env.BEFORE_QUERY || "",
  [AFTER]: process.env.AFTER_QUERY || "",
};
const ROUNDS = Number(process.env.ROUNDS || 9);
const LONG = Number(process.env.LONG || 0);
const ONLY_FIRST = !!process.env.ONLY_FIRST; // (each round its first draw only)
// each round's browser as one that loaded the page before: what the first round's page kept (its localStorage: the
// Sidebar's frame placed as the page starts, from what the last load placed); FRESH=1: nothing kept
const FRESH = !!process.env.FRESH;
const kept = {};
const GROUP = "demo";
const CLAUDE = "Parser fixes",
  CODEX = "Spawn one subagent";
const CHANNELS = {
  [CLAUDE]: "5f0c2a2e-8d1b-4c7e-9a3f-1b2c3d4e5f60",
  [CODEX]: "019a1f2b-3c4d-7e5f-8a9b-0c1d2e3f4a5b",
};
const browser = await chromium.launch({ channel: "chrome" });

const post = async (url, route, body) => {
  const r = await fetch(url + route, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(`${route}: ${r.status} ${await r.text()}`);
  return r.json();
};

/** Each actor's latest user message, as Chat shows it (its first words): what says its pane is drawn. */
async function latestAsks(url) {
  const home = await (await fetch(url + "api/home")).json();
  const out = {};
  for (const g of home.gatherers)
    for (const a of g.agents) {
      const name = Object.keys(CHANNELS).find((n) => CHANNELS[n] === a.channel);
      if (!name) continue;
      const o = await (
        await fetch(
          `${url}api/outline?gatherer=${encodeURIComponent(g.name)}&channel=${encodeURIComponent(a.channel)}`,
        )
      ).json();
      const asks = o.events.filter(
        (e) => e.type === "user_message" && e.text && e.text.trim(),
      );
      out[name] = asks.length
        ? asks[asks.length - 1].text.trim().split("\n")[0].slice(0, 30)
        : "";
    }
  return out;
}

/** In every document: the shared clock, the press's moment, and the first moment the list's rows were drawn. */
const INIT = () => {
  window.__now = () => performance.timeOrigin + performance.now();
  addEventListener("pointerdown", () => (window.__t0 ??= window.__now()), true);
  window.__rows = null;
  const look = () => {
    const n = document.querySelectorAll("#agents .agent").length;
    if (n >= (window.__want || 2)) window.__rows = window.__now();
    else requestAnimationFrame(look);
  };
  requestAnimationFrame(look);
};

/** The document the list draws in: the Sidebar's frame in the side slot, or the page's own. */
async function listDoc(page) {
  const h = await page
    .locator("#slot-side iframe")
    .elementHandle({ timeout: 1000 })
    .catch(() => null);
  return h ? h.contentFrame() : page.mainFrame();
}
/** The document Chat draws the page's own pane in. */
async function chatDoc(page) {
  const h = await page
    .locator("#pane-here iframe.app-frame")
    .elementHandle({ timeout: 30000 });
  return h.contentFrame();
}
/** Every document of the page whose hover card may show: the page's own, and any popup frame. */
const cardDocs = (page) => page.frames();

/** In `doc`: from now, the first frame where `shown()` holds; its moment once it has. */
const watch = (doc, shown) =>
  doc.evaluate((src) => {
    const test = new Function(`return (${src})()`);
    window.__t1 = null;
    const look = () => {
      let holds = false;
      try {
        holds = test();
      } catch {
        holds = false;
      }
      if (holds) window.__t1 = window.__now();
      else requestAnimationFrame(look);
    };
    requestAnimationFrame(look);
  }, shown.toString());
const when = async (doc) => {
  await doc.waitForFunction(() => window.__t1 !== null, null, {
    timeout: 30000,
  });
  return doc.evaluate(() => window.__t1);
};
/** The press's moment: the earliest pointerdown any document of the page noted since `arm`. */
const arm = (page) =>
  Promise.all(
    page
      .frames()
      .map((f) => f.evaluate(() => (window.__t0 = null)).catch(() => {})),
  );
const pressedAt = async (page) => {
  const t = (
    await Promise.all(
      page.frames().map((f) => f.evaluate(() => window.__t0).catch(() => null)),
    )
  ).filter((x) => x !== null && x !== undefined);
  return Math.min(...t);
};
const fn = (src) => new Function(`return ${src}`)();

async function round(url, asks, long) {
  const context = await browser.newContext({
    viewport: { width: 1300, height: 900 },
    ...(kept[url] && !FRESH ? { storageState: kept[url] } : {}),
  });
  await context.addInitScript(INIT);
  await context.addInitScript((n) => (window.__want = n), long ? long : 2);
  const page = await context.newPage();
  await page.goto(url + (QUERY[url] || ""));
  const got = {};
  const pre = long ? "long" : "";
  // the list's first draw: whichever document draws it, from the page's navigation start
  let doc = null;
  for (let i = 0; i < 600 && !doc; i++) {
    for (const f of page.frames())
      if (await f.evaluate(() => window.__rows).catch(() => null)) doc = f;
    if (!doc) await page.waitForTimeout(25);
  }
  if (!doc) throw new Error("the list never drew its rows");
  got[pre + (pre ? "First" : "first")] =
    (await doc.evaluate(() => window.__rows)) -
    (await page.evaluate(() => performance.timeOrigin));
  if (ONLY_FIRST) {
    await page.waitForTimeout(500);
    kept[url] ??= await context.storageState();
    await context.close();
    return got;
  }
  await page.waitForTimeout(1500); // (settled: the first draws over, the slots' apps placed)
  kept[url] ??= await context.storageState();
  doc = await listDoc(page);
  const row = (name) =>
    doc.locator("#agents .agent", { hasText: name }).first();
  const rowShown = (ch) =>
    fn(
      `() => !!document.querySelector('#agents .agent[data-current="true"][data-key$="${ch}"]')`,
    );
  const has = (text) =>
    fn(
      `() => (document.querySelector("#main")?.innerText || "").includes(${JSON.stringify(text)})`,
    );
  // a row pressed: its actor's conversation in its pane, and its row marked the one shown
  const pick = async (name, key) => {
    const chat = await chatDoc(page);
    await watch(chat, has(asks[name]));
    await doc.evaluate(() => (window.__t1x = null));
    await doc.evaluate((src) => {
      const test = new Function(`return (${src})()`);
      const look = () => {
        if (test()) window.__t1x = window.__now();
        else requestAnimationFrame(look);
      };
      requestAnimationFrame(look);
    }, rowShown(CHANNELS[name]).toString());
    await arm(page);
    await row(name).locator(".a-main").click();
    const t0 = await pressedAt(page);
    got[key] = (await when(chat)) - t0;
    await doc.waitForFunction(() => window.__t1x !== null, null, {
      timeout: 30000,
    });
    got[key + "Row"] = (await doc.evaluate(() => window.__t1x)) - t0;
  };
  await pick(CLAUDE, "warm"); // (its first open, Chat's frame loaded: not measured)
  await page.waitForTimeout(400);
  await pick(CODEX, pre ? "longPick" : "pick");
  delete got.warm;
  delete got.warmRow;
  await page.waitForTimeout(300);
  // a change of the home arriving in a row: the actor saved, its bookmark filled; unsaved, not
  const saved = (on) =>
    fn(
      `() => { const r = [...document.querySelectorAll("#agents .agent")].find((n) => (n.dataset.key || "").endsWith("${CHANNELS[CLAUDE]}")); const b = r && r.querySelector(".save-btn"); return !!b && b.classList.contains("on") === ${on}; }`,
    );
  for (const [on, k] of [
    [true, pre ? "longUpdate" : "update"],
    [false, pre ? "longUpdateBack" : "updateBack"],
  ]) {
    await watch(doc, saved(on));
    const t0 = await page.evaluate(() => window.__now());
    await post(url, "api/saved", {
      gatherer: GROUP,
      channel: CHANNELS[CLAUDE],
      saved: on,
    });
    got[k] = (await when(doc)) - t0;
    await page.waitForTimeout(200);
  }
  if (!long) {
    // the hover card: the pointer onto a row, its card drawn; onto the next, that one's
    const cardSays = (name) =>
      fn(
        `() => { const c = document.querySelector(".actor-card"); return !!c && !c.hidden && c.getBoundingClientRect().width > 0 && c.innerText.includes(${JSON.stringify(name)}); }`,
      );
    // a popup's card shown once the page shows its popup too (placed, sized: no longer `.placing`) -- a popup opened
    // anew, not the one before it (marked so)
    const popupShown = () =>
      page.mainFrame().evaluate(() => {
        for (const p of document.querySelectorAll(".app-popup"))
          p.dataset.probeOld = "1";
        window.__t2 = null;
        const look = () => {
          const p = document.querySelector(
            ".app-popup[data-app=sidebar]:not(.waiting):not(.placing):not([data-probe-old])",
          );
          if (p) window.__t2 = window.__now();
          else requestAnimationFrame(look);
        };
        requestAnimationFrame(look);
      });
    const cardFrom = async (name, target) => {
      const watched = new Set(page.frames());
      for (const d of watched) await watch(d, cardSays(name)).catch(() => {});
      await popupShown();
      const box = await row(target).boundingBox();
      const frameBox =
        doc === page.mainFrame()
          ? { x: 0, y: 0 }
          : await page.locator("#slot-side iframe").boundingBox();
      const t0 = await page.evaluate(() => window.__now());
      await page.mouse.move(
        frameBox.x + box.x + box.width / 2,
        frameBox.y + box.y + box.height / 2,
        { steps: 1 },
      );
      for (let i = 0; i < 150; i++) {
        for (const d of page.frames()) {
          if (!watched.has(d)) {
            watched.add(d); // (a popup's frame made since: watched from now)
            await watch(d, cardSays(name)).catch(() => {});
          }
          const t = await d.evaluate(() => window.__t1).catch(() => null);
          if (!t) continue;
          if (d === page.mainFrame()) return t - t0; // the page's own card
          for (let j = 0; j < 150; j++) {
            const shown = await page.evaluate(() => window.__t2);
            if (shown) return Math.max(t, shown) - t0;
            await page.waitForTimeout(10);
          }
        }
        await page.waitForTimeout(10);
      }
      throw new Error(`no card for ${name}`);
    };
    await page.mouse.move(1200, 850);
    await page.waitForTimeout(500);
    // (none shown, where the card is not drawn yet: not counted)
    got.card = await cardFrom(CLAUDE, CLAUDE).catch(() => NaN);
    got.cardNext = await cardFrom(CODEX, CODEX).catch(() => NaN);
    await page.mouse.move(1200, 850);
    await page.waitForTimeout(600);
    // the rail folded, and the list opened again: each by its button, its rows drawn
    const railShown = () =>
      [...document.querySelectorAll("#rail .r-actor")].some(
        (n) => n.getBoundingClientRect().width > 0,
      );
    const listShown = () =>
      [...document.querySelectorAll("#agents .agent")].some(
        (n) => n.getBoundingClientRect().width > 0,
      );
    for (const [k, test] of [
      ["fold", railShown],
      ["unfold", listShown],
    ]) {
      let btn = null; // (the one in sight: the list's head's, or the rail's; in whichever document has it)
      for (const d of page.frames())
        if (
          !btn &&
          (await d
            .locator(".lb-fold:visible")
            .count()
            .catch(() => 0))
        )
          btn = d.locator(".lb-fold:visible").first();
      await watch(doc, test);
      await arm(page);
      await btn.click();
      got[k] = (await when(doc)) - (await pressedAt(page));
      await page.waitForTimeout(300);
    }
  }
  await context.close();
  return got;
}

const urls = { before: BEFORE, after: AFTER };
const asks = await latestAsks(BEFORE);
const runs = { before: [], after: [] };
await round(BEFORE, asks, 0); // (each warmed once: the first page load of a dashboard builds what it keeps)
await round(AFTER, asks, 0);
for (let i = 0; i < ROUNDS; i++)
  for (const side of i % 2 ? ["after", "before"] : ["before", "after"])
    runs[side].push(await round(urls[side], asks, 0));
const longRuns = { before: [], after: [] };
if (LONG) {
  for (const url of [BEFORE, AFTER]) {
    const home = await (await fetch(url + "api/home")).json();
    const cwd = home.cwd || home.home_dir || "/tmp";
    const have = home.gatherers.find((g) => g.name === GROUP).agents.length;
    for (let i = have; i < LONG + 2; i++)
      await post(url, "api/sessions", {
        gatherer: GROUP,
        cwd,
        harness: "claude",
      });
  }
  for (let i = 0; i < Math.max(3, Math.ceil(ROUNDS / 2)); i++)
    for (const side of i % 2 ? ["after", "before"] : ["before", "after"])
      longRuns[side].push(await round(urls[side], asks, LONG + 2));
}
await browser.close();
const quantile = (a, q) =>
  [...a].sort((x, y) => x - y)[
    Math.min(a.length - 1, Math.floor(a.length * q))
  ];
const summary = {};
for (const all of [runs, longRuns])
  for (const side of ["before", "after"])
    for (const k of Object.keys(all[side][0] || {}))
      (summary[k] ||= {})[side] = {
        median: +quantile(
          all[side].map((r) => r[k]).filter((x) => !Number.isNaN(x)),
          0.5,
        )?.toFixed(1),
        p90: +quantile(
          all[side].map((r) => r[k]).filter((x) => !Number.isNaN(x)),
          0.9,
        )?.toFixed(1),
      };
fs.writeFileSync(OUT, JSON.stringify({ summary, runs, longRuns }, null, 1));
console.log(JSON.stringify(summary, null, 1));
