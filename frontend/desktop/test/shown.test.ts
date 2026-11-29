// frontend/desktop/src/shown.ts: the app's note, then the platform's page -- one load at a time. A fake window whose
// loads settle as Electron's webContents.loadURL settles them.
import assert from "node:assert/strict";
import { test } from "node:test";
import { NOTE_WAIT, notePage, show, type Showing } from "../src/shown.ts";

const PLATFORM = "http://127.0.0.1:4200/";
const RETRY = "ag-retry:";

/** A load's failing, as Electron words it. */
const failure = (code: number, url: string) =>
  Object.assign(new Error(`${code === -3 ? "ERR_ABORTED" : "ERR_FAILED"} (${code}) loading '${url}'`), { errno: code, url });

/** A window's loads, settled as Electron's loadURL settles them (its lib/browser/api/web-contents.ts): each load asked
 * hears the window's main frame from then on, whichever load it is of -- the first to finish or fail settles it (a
 * failure kept: settled by a finish after it, still failed), and a load started after its own cuts it off (ERR_ABORTED).
 * The test says when the window's load finishes or fails. */
class Window {
  readonly asked: string[] = [];
  private readonly hearing = new Set<{ started(url: string): void; finished(): void; failed(e: Error): void }>();
  loadURL(url: string): Promise<void> {
    this.asked.push(url);
    const done = new Promise<void>((resolve, reject) => {
      let error: Error | null = null;
      let started = false;
      const end = () => {
        this.hearing.delete(me);
        if (error) reject(error);
        else resolve();
      };
      const me = {
        started: (u: string) => {
          if (started) {
            error = failure(-3, u);
            end();
          }
          started = true;
        },
        finished: end,
        failed: (e: Error) => {
          error ??= e;
          end();
        },
      };
      this.hearing.add(me);
    });
    for (const h of [...this.hearing]) h.started(url);
    return done;
  }
  /** The load going on finished: told to every load hearing. */
  finish(): void {
    for (const h of [...this.hearing]) h.finished();
  }
  /** The load of `url` failed (cut off: -3): told to every load hearing. */
  fail(code: number, url: string): void {
    for (const h of [...this.hearing]) h.failed(failure(code, url));
  }
  /** What it was last asked to load. */
  get last(): string {
    return this.asked[this.asked.length - 1];
  }
}

/** Showing the platform in `w`: its notes as main.ts loads them, the platform `find` gives. */
const showing = (w: Window, find: () => Promise<string> = async () => PLATFORM): Showing => ({
  note: (text, retry) => w.loadURL(notePage(text, false, retry ? RETRY : undefined)).catch(() => {}),
  find,
  load: (url) => w.loadURL(url),
});
const settled = () => new Promise((r) => setImmediate(r));
const isNote = (url: string, words: string) => url.startsWith("data:") && decodeURIComponent(url).includes(words);

test("Electron's loads, as the fake plays them: one asked while another loads is failed by the other's being cut off", async () => {
  const w = new Window();
  const note = notePage("Starting the platform…", false);
  void w.loadURL(note).catch(() => {});
  const page = w.loadURL(PLATFORM);
  w.fail(-3, note); // (the note's load, cut off by the page's)
  await assert.rejects(page, /\(-3\) loading 'data:/); // the error the app showed in the platform's place
});

test("the platform found while the note still loads: its page asked once the note's load is over", async () => {
  const w = new Window();
  const shown = show(showing(w), "/h");
  await settled();
  assert.equal(w.asked.length, 1); // (the note alone: the platform found, its page not asked yet)
  assert.ok(isNote(w.last, "Starting the platform…"));
  w.finish(); // the note loaded
  await settled();
  assert.equal(w.last, PLATFORM);
  w.finish(); // the platform's page loaded
  await shown;
  assert.equal(w.asked.length, 2); // no note of a failure after it
});

test("the note's load cut off: the platform's page loaded all the same, no failure of its", async () => {
  const w = new Window();
  const shown = show(showing(w), "/h");
  await settled();
  w.fail(-3, w.last);
  await settled();
  assert.equal(w.last, PLATFORM);
  w.finish();
  await shown;
  assert.equal(w.asked.length, 2);
});

test("the platform's own load cut off by a newer one: no note of a failure -- the window is the newer one's", async () => {
  const w = new Window();
  const shown = show(showing(w), "/h");
  await settled();
  w.finish();
  await settled();
  assert.equal(w.last, PLATFORM);
  void w.loadURL(`${PLATFORM}?again`).catch(() => {}); // (another load of the window's, started meanwhile)
  await shown;
  assert.deepEqual(w.asked.slice(1), [PLATFORM, `${PLATFORM}?again`]);
});

test("the platform's page failing to load: the note of why, with Try again", async () => {
  const w = new Window();
  const shown = show(showing(w), "/h");
  await settled();
  w.finish();
  await settled();
  w.fail(-102, PLATFORM); // (refused)
  await shown;
  assert.ok(isNote(w.last, "(-102) loading 'http://127.0.0.1:4200/'"));
  assert.ok(isNote(w.last, "Home: /h"));
  assert.ok(decodeURIComponent(w.last).includes(`href="${RETRY}"`));
});

test("no platform to show: the note of why, with Try again", async () => {
  const w = new Window();
  const shown = show(
    showing(w, async () => {
      throw new Error("Port 4200 is taken by another program, so this home's platform can't start there.");
    }),
    "/h",
  );
  await settled();
  w.finish();
  await shown;
  assert.equal(w.asked.length, 2);
  assert.ok(isNote(w.last, "Port 4200 is taken by another program"));
  assert.ok(decodeURIComponent(w.last).includes(`href="${RETRY}"`));
});

test("a note whose load never ends: the platform's page asked all the same, after a while", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const w = new Window();
  const shown = show(showing(w), "/h");
  await settled();
  assert.equal(w.asked.length, 1);
  t.mock.timers.tick(NOTE_WAIT);
  await settled();
  assert.equal(w.last, PLATFORM);
  w.finish();
  await shown;
});
