// groups_speed.py's driver: Manage groups on two dashboards in Chrome, a round of each in turn. Run from
// frontend/compositor (its Playwright). Manage groups is found where it draws: in the page itself (before step 10's
// switch), or in the overlay's frame (Groups, apps/groups) -- each moment timed by the browser's one clock
// (performance.timeOrigin + performance.now(), the same in every document of the page).
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

const { chromium } = createRequire(path.join(process.cwd(), "package.json"))("@playwright/test");

const { BEFORE, AFTER, OUT } = process.env;
const ROUNDS = Number(process.env.ROUNDS || 9);
const CLAUDE = "Parser fixes";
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

/** The home made ready once: a group Lab, a folder Work in demo holding Claude Code's actor. -> Work's id. */
async function ready(url) {
  const home = await (await fetch(url + "api/home")).json();
  if (!home.merged) throw new Error(`${url}: the home is not merged`);
  if (!home.gatherers.some((g) => (home.titles || {})[g.name] === "Lab" || g.name === "Lab"))
    await post(url, "api/gatherers", { name: "Lab" }); // (a group of its own: groups.create's, as the page has no route of it)
  const demo = home.gatherers.find((g) => g.name === "demo");
  const claude = demo.agents.find((a) => a.harness === "claude");
  let work = ((home.folders || {}).demo || { folders: [] }).folders.find((f) => f.name.startsWith("Work"));
  if (!work) {
    const got = await post(url, "api/folders", { gatherer: "demo", do: "new", name: "Work" });
    work = { id: got.made };
    await post(url, "api/folders", { gatherer: "demo", do: "file", channels: [claude.channel], folder: work.id });
  }
  return work.id;
}

/** The document Manage groups draws in now: the page's, or the overlay's frame (Groups'). */
async function groupsDoc(page) {
  for (let i = 0; i < 200; i++) {
    for (const f of page.frames())
      if (await f.evaluate(() => !!document.querySelector("dialog.mg-dialog")).catch(() => false)) return f;
    await page.waitForTimeout(25);
  }
  throw new Error("no Manage groups");
}

/** In `frame`: the time of the first frame drawn once `shown()` holds there, watched from now. */
const watch = (frame, shown) =>
  frame.evaluate((src) => {
    const test = new Function(`return (${src})()`);
    window.__t1 = null;
    const look = () => {
      if (test()) window.__t1 = performance.timeOrigin + performance.now();
      else requestAnimationFrame(look);
    };
    requestAnimationFrame(look);
  }, shown.toString());
const when = async (frame) => {
  await frame.waitForFunction(() => window.__t1 !== null, null, { timeout: 30000 });
  return frame.evaluate(() => window.__t1);
};
/** In `frame`: the time of the next `type` event there (captured), from now. */
const mark = (frame, type) =>
  frame.evaluate((t) => {
    window.__t0 = null;
    addEventListener(t, () => (window.__t0 ??= performance.timeOrigin + performance.now()), {
      capture: true,
      once: true,
    });
  }, type);
const marked = (frame) => frame.evaluate(() => window.__t0);
/** Whether an element of `sel` holding `text` is drawn, with a box, in the document it runs in. */
const drawnFn = (sel, text) =>
  new Function(
    `return () => [...document.querySelectorAll(${JSON.stringify(sel)})].some((n) => ` +
      `n.textContent.includes(${JSON.stringify(text)}) && n.getBoundingClientRect().width > 0)`,
  )();

async function round(url, n) {
  const work = await ready(url);
  const page = await browser.newPage({ viewport: { width: 1300, height: 900 } });
  await page.goto(url);
  await page.locator("#agents .gatherer-row", { hasText: "demo" }).waitFor(); // (Claude Code's actor in Work, folded)
  await page.waitForTimeout(800); // (the page settled: its first draws over, a slot's frame loaded)
  const got = {};
  // opened: the press on its button to its rows drawn
  await page.locator("#about-btn").click();
  await page.locator("#manage-groups").waitFor();
  const slot = await page.$("#slot-overlay .app-pane[data-app=groups] iframe"); // Groups' frame, if it is an app
  const target = slot ? await slot.contentFrame() : null;
  if (target) await target.waitForFunction(() => !!document.querySelector("dialog.mg-dialog .mg-row"));
  // (in the page: its own rows, or the overlay's box shown -- Groups' frame, kept laid out while out of sight, drawn in
  // the same frame as the page around it, its rows drawn already)
  const rowsShown = () =>
    [...document.querySelectorAll("dialog.mg-dialog .mg-row")].some((r) => r.getBoundingClientRect().width > 0) ||
    !!document.querySelector("#slot-overlay:not([hidden]) .app-pane[data-app=groups]:not([hidden]) iframe");
  await watch(page.mainFrame(), rowsShown);
  await mark(page.mainFrame(), "pointerdown");
  await page.locator("#manage-groups").click();
  got.open = (await when(page.mainFrame())) - (await marked(page.mainFrame()));
  const doc = await groupsDoc(page);
  const row = (text) =>
    doc.locator("dialog.mg-dialog .mg-row").filter({ has: doc.locator(".mg-name", { hasText: text }) }).first();
  // a move's question: the drop to its lines drawn, with the server's plan
  await watch(doc, drawnFn("dialog.mv-dialog .mv-line", "moves from"));
  await mark(doc, "drop");
  await row(CLAUDE).dragTo(row("Lab"));
  got.question = (await when(doc)) - (await marked(doc));
  await doc.locator("dialog.mv-dialog").getByRole("button", { name: "Cancel" }).click();
  await doc.locator("dialog.mv-dialog").waitFor({ state: "detached" });
  // a folder named in Work's row: Enter to its row drawn
  const name = `Drafts ${n}`;
  await row("Work").hover();
  await row("Work").getByRole("button", { name: /^New folder in Work/ }).click();
  await doc.locator(".mg-input").fill(name);
  await watch(doc, drawnFn("dialog.mg-dialog .mg-row", name));
  await mark(doc, "keydown");
  await doc.locator(".mg-input").press("Enter");
  got.folder = (await when(doc)) - (await marked(doc));
  // Work renamed elsewhere: sent, to its new name drawn
  const to = `Work ${n}`;
  await watch(doc, drawnFn("dialog.mg-dialog .mg-row", to));
  const sent = await page.evaluate(
    async ([id, to]) => {
      const t0 = performance.timeOrigin + performance.now();
      await fetch("/api/folders", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ gatherer: "demo", do: "rename", id, to }),
      });
      return t0;
    },
    [work, to],
  );
  got.update = (await when(doc)) - sent;
  await page.close();
  return got;
}

const urls = { before: BEFORE, after: AFTER };
const runs = { before: [], after: [] };
let n = 0;
await round(BEFORE, n++); // (each warmed once: the first page load of a dashboard builds what it keeps)
await round(AFTER, n++);
for (let i = 0; i < ROUNDS; i++)
  for (const side of i % 2 ? ["after", "before"] : ["before", "after"]) runs[side].push(await round(urls[side], n++));
await browser.close();
const median = (a) => [...a].sort((x, y) => x - y)[Math.floor(a.length / 2)];
const p90 = (a) => [...a].sort((x, y) => x - y)[Math.min(a.length - 1, Math.floor(a.length * 0.9))];
const summary = {};
for (const side of ["before", "after"])
  for (const k of Object.keys(runs[side][0]))
    (summary[k] ||= {})[side] = `${median(runs[side].map((r) => r[k])).toFixed(1)} (${p90(runs[side].map((r) => r[k])).toFixed(1)})`;
fs.writeFileSync(OUT, JSON.stringify({ summary, runs }, null, 1));
console.log(JSON.stringify(summary, null, 1));
