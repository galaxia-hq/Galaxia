// Memo's backend: Notepad's (tests/apps/notepad/notepad/backend.py) in TypeScript, on @galaxia/app -- `setup(galaxia)`
// registers what it answers on the `galaxia` object (connect()'s, in main.ts, or a test's FakeGalaxia's):
//
// - its tool `add` keeps a note as an event, and tells the open panels;
// - an agent attached is told what the memo holds, and the panels who is attached now ({agents: [...]});
// - its panel's requests, each a route: `count` (how many notes, how many panels open), `remind` (a notification a few
//   seconds later, after the user's setting), `ticks` (a few server-sent events), `frames` (a stream of frames, each a
//   head and bytes), `export` (the notes written to a file in its data folder, which the dashboard serves), `peek?path=`
//   (whatever file it is asked for, which the dashboard serves only from the folders the app may serve), `told` (what
//   the dashboard tells it: the panel a request comes from, who made the instance's last `add`, its home, its clock);
// - its settings, read once and kept as the user changes them; the panels open, kept as each opens and closes.
import fs from "node:fs";
import path from "node:path";
import { GalaxiaError, Invalid, Response, ToolResult, type Galaxia, type GalaxiaEvent, type Here } from "@galaxia/app";

export function setup(galaxia: Galaxia): void {
  const panels = new Map<string, Set<string>>(); // an instance's id -> its panels open
  const lastAdd = new Map<string, { channel: string | null; panel: string | null }>();
  let settings: Record<string, unknown> | null = null; // read once, then as the user changes them

  const notes = async (here: Here) =>
    ((await here.events.read(["memo.added"])) as GalaxiaEvent[]).map((e) => String(e.payload.text));
  const setting = async (name: string) => (settings ||= await galaxia.settings.get())[name];

  galaxia.instances.onOpen((here) => ({ title: path.basename(here.instance.folder || "") || "Memo" }));

  // -- its agents

  galaxia.tools.handle("add", async (here, args, caller) => {
    const text = String(args.text ?? "").trim();
    if (!text) return ToolResult.error("memo_add takes the note's `text`");
    await here.events.insert([{ type: "memo.added", payload: { text }, properties: { by: caller.channel || "user" } }]);
    lastAdd.set(here.instance.id, { channel: caller.channel, panel: caller.panel });
    await here.panels.tell({ said: `kept: ${text}` });
    return `kept: ${text}`;
  });

  galaxia.agents.onAttached(async (here, channel) => {
    const held = await notes(here);
    await here.agents.tell(held.length ? `The memo holds: ${held.join("; ")}` : "The memo is empty.", {
      channel,
      author: "the memo",
    });
    await here.panels.tell({ agents: await here.agents.attached() });
  });

  galaxia.agents.onDetached(async (here) => {
    await here.panels.tell({ agents: await here.agents.attached() });
  });

  // -- its panels, and its settings

  galaxia.panels.onOpen((here, panel) => {
    if (!panels.has(here.instance.id)) panels.set(here.instance.id, new Set());
    panels.get(here.instance.id)!.add(panel);
  });
  galaxia.panels.onClose((here, panel) => void panels.get(here.instance.id)?.delete(panel));
  galaxia.settings.onChange((now) => void (settings = { ...now }));

  // -- its panel's requests

  galaxia.requests.get("count", async (here) => ({
    notes: (await notes(here)).length,
    panels: panels.get(here.instance.id)?.size || 0,
  }));

  galaxia.requests.post("remind", async (here, body: { after?: unknown; text?: unknown }, _values, request) => {
    const asked = { ...request.query, ...body };
    const after = number(asked.after, Number((await setting("remind_after")) || 5), 0, 60, "after");
    const text = String(asked.text ?? "").trim();
    const ring = () =>
      here.notices
        .send("A reminder from your memo", { text: text || "You asked to be reminded.", show: ["ag", "system"], where: { note: text } })
        .catch((e) => {
          if (!(e instanceof GalaxiaError)) throw e; // its instance closed meanwhile
        });
    setTimeout(ring, after * 1000).unref(); // (none keeps its process from ending)
    return { in: after };
  });

  galaxia.requests.get("ticks", (_here, query) => Response.events(ticks(number(query.n, 3, 0, 50, "n"))));
  galaxia.requests.get("frames", (_here, query) => Response.stream(frames(number(query.n, 3, 0, 50, "n"))));

  galaxia.requests.get("export", async (here, query) => {
    const file = path.join(await galaxia.data.folder(), `${here.instance.id}.md`);
    fs.writeFileSync(file, (await notes(here)).map((n) => `- ${n}\n`).join(""));
    return Response.fileAt(file, { mediaType: "text/markdown; charset=utf-8", filename: "notes.md", download: !!query.dl });
  });

  galaxia.requests.get("peek", (_here, query) => Response.fileAt(String(query.path || "")));

  galaxia.requests.get("told", async (here, _query, _values, request) => ({
    panel: request.panel,
    last_add: lastAdd.get(here.instance.id) ?? null,
    home: await galaxia.data.home(),
    now: Date.now() / 1000, // (a test harness's dashboard holds its apps' clocks as its own)
  }));
}

/** `given` as a number between `least` and `most`; `fallback` where it says none. Invalid: not a number. */
function number(given: unknown, fallback: number, least: number, most: number, key: string): number {
  const n = given === undefined || given === null || given === "" ? fallback : Number(given);
  if (Number.isNaN(n)) throw new Invalid(`${key}: a number, please`);
  return Math.min(Math.max(n, least), most);
}

/** n server-sent events, `tick` {n}, a hundredth of a second apart. */
async function* ticks(n: number): AsyncGenerator<[string, unknown]> {
  for (let i = 0; i < n; i++) {
    await new Promise((r) => setTimeout(r, 10));
    yield ["tick", { n: i }];
  }
}

/** n frames, each its number and that many bytes, then one with no data: the end. */
function* frames(n: number): Generator<[Record<string, unknown>, Uint8Array | null]> {
  for (let i = 0; i < n; i++) yield [{ n: i }, Uint8Array.from({ length: i + 1 }, (_, k) => k)];
  yield [{ done: true }, null];
}
