// settings_speed.py's driver: Settings and the app manager on two dashboards in Chrome, a round of each in turn. Run
// from frontend/compositor (its Playwright). A page whose Settings is its own (#about: the page's popover, the Apps page
// in a tab) is driven there; one whose Settings is the first party app's, in that app's panel (its frame).
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

const { chromium } = createRequire(path.join(process.cwd(), "package.json"))(
  "@playwright/test",
);

const { BEFORE, AFTER, OUT, APP_FOLDER } = process.env;
const ROUNDS = Number(process.env.ROUNDS || 7);
const browser = await chromium.launch({ channel: "chrome" });

/** From a press (`press`, in `pressIn`: the page or a frame) to the first frame of `showIn` where `shown()` holds:
 * ms, by the computer's clock both read (performance.timeOrigin + now, the same in a page and its frames). */
async function timed(pressIn, press, showIn, shown) {
  await pressIn.evaluate(() => {
    window.__t0 = null;
    addEventListener(
      "pointerdown",
      () => (window.__t0 ??= performance.timeOrigin + performance.now()),
      {
        capture: true,
        once: true,
      },
    );
  });
  await showIn.evaluate((src) => {
    const test = new Function(`return (${src})()`);
    window.__t1 = null;
    const look = () => {
      if (test()) window.__t1 = performance.timeOrigin + performance.now();
      else requestAnimationFrame(look);
    };
    requestAnimationFrame(look);
  }, shown.toString());
  await press();
  await showIn.waitForFunction(() => window.__t1 !== null, null, {
    timeout: 30000,
  });
  const t0 = await pressIn.evaluate(() => window.__t0);
  const t1 = await showIn.evaluate(() => window.__t1);
  if (t0 === null) throw new Error("no press seen");
  return Math.max(0, t1 - t0);
}

/** The page's own Settings: the popover, the Apps page in a tab. */
async function pageRound(page) {
  const got = {};
  got.settings = await timed(
    page,
    () => page.locator("#about-btn").click(),
    page,
    () =>
      !document.getElementById("about").hidden &&
      !!document.getElementById("cfg-model-name")?.value,
  );
  got.apps = await timed(
    page,
    () => page.locator("#manage-apps").click(),
    page,
    () =>
      !!document.querySelector(
        ".work > .lay-empty.ap:not([hidden]) .ap-row[data-app]",
      ),
  );
  return {
    ...got,
    ...(await install(
      page,
      page.locator(".work > .lay-empty.ap:not([hidden])"),
      page,
    )),
  };
}

/** Settings as the first party app's panel: opened from the logo's menu ("Open Settings"), its frame driven -- the
 * model's box first holding the model seen in the frame itself (an init script, which runs in every frame: its first
 * animation frame holding it), the press in the page. */
async function panelRound(page) {
  const got = {};
  await page.locator("#about-btn").click();
  await page.evaluate(() => {
    window.__t0 = null;
    addEventListener(
      "pointerdown",
      () => (window.__t0 ??= performance.timeOrigin + performance.now()),
      {
        capture: true,
        once: true,
      },
    );
  });
  await page.locator("#open-settings").click();
  const pane = page.locator('.app-pane[data-app="settings"] iframe'); // (in its tab: the work area's box)
  await pane.waitFor({ timeout: 30000 });
  const frame = await (await pane.elementHandle()).contentFrame();
  await frame.waitForFunction(() => window.__modelAt !== undefined, null, {
    timeout: 30000,
  });
  got.settings =
    (await frame.evaluate(() => window.__modelAt)) -
    (await page.evaluate(() => window.__t0));
  got.apps = await timed(
    frame,
    () => frame.locator("#nav-apps").click(),
    frame,
    () => !!document.querySelector(".ap-row[data-app]"),
  );
  return {
    ...got,
    ...(await install(frame, frame.locator("#part-apps"), frame)),
  };
}

/** An app from a folder checked, installed, then uninstalled: in `doc` (the page, or Settings' frame). */
async function install(doc, box, dialogIn) {
  const got = {};
  await box
    .getByRole("button", { name: "+ Install from a folder or git URL…" })
    .click();
  const dialog = dialogIn.getByRole("dialog");
  await dialog.getByLabel("Folder or git URL").fill(APP_FOLDER);
  got.check = await timed(
    doc,
    () => dialog.getByRole("button", { name: "Check" }).click(),
    doc,
    () =>
      [...document.querySelectorAll("[role=dialog] h2")].some(
        (h) => h.textContent === "Install Probe pad?",
      ),
  );
  got.install = await timed(
    doc,
    () => dialog.getByRole("button", { name: "Install", exact: true }).click(),
    doc,
    () =>
      (document.querySelector(".ap-note")?.textContent || "").includes(
        "Installed Probe pad",
      ) && !!document.querySelector('.ap-row[data-app="probe_pad"]'),
  );
  await box.locator('.ap-row[data-app="probe_pad"] .ap-more').click();
  await dialogIn.getByRole("menuitem", { name: "Uninstall…" }).click();
  got.uninstall = await timed(
    doc,
    () =>
      dialog.getByRole("button", { name: "Uninstall", exact: true }).click(),
    doc,
    () =>
      !document.querySelector('.ap-row[data-app="probe_pad"]') &&
      (document.querySelector(".ap-note")?.textContent || "").includes(
        "Uninstalled Probe pad",
      ),
  );
  return got;
}

async function round(url) {
  const page = await browser.newPage({
    viewport: { width: 1300, height: 900 },
  });
  // in Settings' frame, as it loads: when its model's box first holds the model (a panel's frame: nothing elsewhere)
  await page.addInitScript(() => {
    const look = () => {
      if (document.getElementById("cfg-model-name")?.value)
        window.__modelAt = performance.timeOrigin + performance.now();
      else requestAnimationFrame(look);
    };
    if (location.search.includes("instance=")) requestAnimationFrame(look);
  });
  await page.goto(url);
  await page.locator("#agents .agent").first().waitFor();
  await page.waitForTimeout(1500); // (the page settled: its first draws over, and idle -- Settings' instance opened)
  const own = await page.evaluate(() => !!document.getElementById("cfg"));
  try {
    return await (own ? pageRound(page) : panelRound(page));
  } finally {
    await page.close();
  }
}

const runs = { before: [], after: [] };
for (let i = 0; i < ROUNDS; i++)
  for (const [k, url] of [
    ["before", BEFORE],
    ["after", AFTER],
  ])
    runs[k].push(await round(url));
await browser.close();

const median = (xs) => {
  const s = [...xs].sort((a, b) => a - b);
  return s.length % 2
    ? s[(s.length - 1) / 2]
    : (s[s.length / 2 - 1] + s[s.length / 2]) / 2;
};
const p90 = (xs) =>
  [...xs].sort((a, b) => a - b)[
    Math.min(xs.length - 1, Math.floor(xs.length * 0.9))
  ];
const summary = {};
for (const k of Object.keys(runs))
  for (const m of Object.keys(runs[k][0] || {})) {
    const xs = runs[k].map((r) => r[m]).filter((x) => typeof x === "number");
    (summary[m] ||= {})[k] = {
      median: +median(xs).toFixed(1),
      p90: +p90(xs).toFixed(1),
      n: xs.length,
    };
  }
fs.writeFileSync(OUT, JSON.stringify({ summary, runs }, null, 2));
console.log(JSON.stringify(summary, null, 2));
