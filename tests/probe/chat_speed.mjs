// chat_speed.py's driver: the dashboard's page in Chrome, each measure taken in the page itself (its clock), a frame of
// the page's WebSockets timed as it goes out or comes in (an init script wraps WebSocket: the page's stream, /api/ws, and
// its own connection, /_galaxia/ws, alike). Run from a checkout's frontend/compositor (its Playwright).
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

const { chromium } = createRequire(path.join(process.cwd(), "package.json"))("@playwright/test");
const { DASH, SID, ACTORS, OUT, WHICH, AGENTS, PROBE_GOT, PYTHON, ASK, AG_HOME } = process.env;
const { DatabaseSync } = await import("node:sqlite");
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

const results = { which: WHICH, agents: AGENTS, firstOpen: [], switchNew: [], switchKept: [], sentShown: [],
  sentInView: [], sentHad: [], sentKept: [], esc: [], escRefused: [], answered: [], answerHad: [], answerKept: [],
  answerRefused: [] };

/** When (epoch ms) the group's log stored the dashboard's own event of `type` whose payload holds `word` -- ag's time of
 * it, `inserted_at` -- waited for 10 s at most; null then. */
async function keptAt(type, word) {
  const home = path.join(AG_HOME, "context.db");
  const file = fs.existsSync(home) ? home : path.join(AG_HOME, "gatherers", "g", "context.db");
  const end = Date.now() + 10000;
  while (Date.now() < end) {
    const db = new DatabaseSync(file, { readOnly: true });
    try {
      const row = db.prepare("SELECT e.inserted_at AS at FROM events e JOIN event_types t ON t.event_type_id = " +
        "e.event_type_id WHERE t.name = ? AND e.payload_json LIKE ? ORDER BY e.row_id LIMIT 1").get(type, `%${word}%`);
      if (row) return Date.parse(row.at);
    } catch {
      // (written meanwhile: looked at again)
    } finally {
      db.close();
    }
    await new Promise((r) => setTimeout(r, 10));
  }
  return null;
}

/** When (epoch ms) the stand-in harness first read what `holds` takes, at or after `since` (epoch ms): its
 * terminal_speed_ag.py writes each read to PROBE_GOT. Waited for 10 s at most; null then. */
async function hadAt(since, holds) {
  const end = Date.now() + 10000;
  while (Date.now() < end) {
    const lines = fs.existsSync(PROBE_GOT) ? fs.readFileSync(PROBE_GOT, "utf8").split("\n").filter(Boolean) : [];
    for (const line of lines) {
      const got = JSON.parse(line);
      if (got.at * 1000 >= since && holds(got.got)) return got.at * 1000;
    }
    await new Promise((r) => setTimeout(r, 20));
  }
  return null;
}
const ask = (how, call) => execFileSync(PYTHON, [ASK, how, "g", SID, call], { env: process.env, stdio: "inherit" });
/** Actor `c`'s row in the list (its data-key: its group and channel). */
const rowOf = (c) => page.locator(`#agents [data-key="g/${c}"]`).first();

for (let i = 0; i < ROUNDS; i++) {
  results.firstOpen.push(await load());
  await page.waitForTimeout(800);
  // the two actors with a conversation: each switched to, not shown on this page before -- then back and forth, each
  // shown before (the one the page showed first, if it is one of them, is shown before already)
  const shown = await page.evaluate(() => decodeURIComponent(document.querySelector("#main #chat-list.files").dataset.sig));
  const steps = [
    [A, shown === key(A) ? results.switchKept : results.switchNew],
    [B, shown === key(B) ? results.switchKept : results.switchNew],
    [A, results.switchKept],
    [B, results.switchKept],
  ];
  for (const [c, list] of steps) {
    await rowOf(c).evaluate((n) => (window.__probeRow = n));
    list.push(await timed("(window.__probeRow.querySelector('.a-main') || window.__probeRow).click();", DRAWN, key(c)));
    await page.waitForTimeout(500);
  }
  // a message sent to the session of its own (its terminal open): Enter to it drawn, and to the server's view having it
  await rowOf(SID).evaluate((n) => (window.__probeRow = n));
  await timed("(window.__probeRow.querySelector('.a-main') || window.__probeRow).click();", ANY_DRAWN, null);
  await page.waitForTimeout(500);
  const word = `probe-${Date.now()}-${i}`;
  await page.locator("#composer-text").fill(word);
  const sent = await page.evaluate(async (word) => {
    const box = document.querySelector("#composer-text");
    const t0 = performance.now();
    const epoch = performance.timeOrigin + t0;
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
    return { shown, inView, epoch };
  }, word);
  results.sentShown.push(sent.shown);
  results.sentInView.push(sent.inView);
  const had = await hadAt(sent.epoch - 1, (got) => got.includes(word));          // in its terminal: the harness has it
  results.sentHad.push(had === null ? null : had - sent.epoch);
  const kept = await keptAt("chat_sent", word);                                  // its chat_sent in the group's log
  results.sentKept.push(kept === null ? null : kept - sent.epoch);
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
        if (back) return { ms: back.at - t0, refused: back.data.includes('"error"') };
      }
      if (performance.now() - t0 > 5000) return null;
      await new Promise((r) => setTimeout(r, 1));
    }
  }, word2);
  results.esc.push(esc ? esc.ms : null);
  results.escRefused.push(esc ? esc.refused : null);
  await page.waitForTimeout(1200);
  // a question its turn waits on (as Claude Code's hook records one: chat_speed_ask.py), answered as Chat answers it --
  // the page's agents.answer -- to the dashboard's answer, and to the harness having the option's key typed
  const call = `probe-q-${Date.now()}-${i}`;
  ask("ask", call);
  const asking = await page.evaluate(async ({ sid, call }) => {
    const end = performance.now() + 10000;
    while (performance.now() < end) {
      const st = await window.agPage.galaxia.system.agents.state(sid);
      if (st && st.asking && (st.asking.id === call || st.asking.call === call)) return true;
      await new Promise((r) => setTimeout(r, 50));
    }
    return false;
  }, { sid: SID, call });
  let answer = null;
  if (asking) {
    answer = await page.evaluate(async ({ sid, call }) => {
      const t0 = performance.now();
      const epoch = performance.timeOrigin + t0;
      let refused = false;
      try {
        await window.agPage.galaxia.system.agents.answer(sid, call, { answers: [{ options: [0] }] });
      } catch {
        refused = true;
      }
      return { ms: performance.now() - t0, epoch, refused };
    }, { sid: SID, call });
  }
  const keyed = answer && !answer.refused ? await hadAt(answer.epoch - 1, (got) => got === "1") : null;
  results.answered.push(answer ? answer.ms : null);
  results.answerRefused.push(answer ? answer.refused : null);
  results.answerHad.push(keyed === null ? null : keyed - answer.epoch);
  const given = answer && !answer.refused ? await keptAt("answer_given", call) : null;   // its answer_given kept
  results.answerKept.push(given === null ? null : given - answer.epoch);
  ask("settle", call);
  await page.waitForTimeout(1200);
}

const stat = (xs) => {
  const v = xs.filter((x) => typeof x === "number").sort((a, b) => a - b);
  return v.length ? { n: v.length, median: +v[Math.floor(v.length / 2)].toFixed(1), max: +v[v.length - 1].toFixed(1) } : null;
};
const count = (xs) => xs.filter((x) => x === true).length;                // of the refusals: how many
const summary = Object.fromEntries(Object.entries(results).map(([k, v]) =>
  [k, !Array.isArray(v) ? v : k.endsWith("Refused") ? count(v) : stat(v)]));
fs.writeFileSync(OUT, JSON.stringify({ summary, results }, null, 1));
console.log(JSON.stringify(summary, null, 1));
await browser.close();
