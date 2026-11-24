// The panel kit (application_layer/app_kit/js/galaxia.js, served to each panel at /_ag/galaxia.js), loaded as a panel
// loads it, in a frame whose page this test plays: its `galaxia` object has the definition's calls and handlers
// (galaxia-calls.gen.ts, from galaxia_app's definition), each posting its call by its name; and the old kit's `ag`
// (AgApp.connect(), deprecated) makes each of its calls as one of the object's.
import { readFileSync } from "node:fs";
import path from "node:path";
import { beforeEach, describe, expect, it } from "vitest";
import { CALLS, HANDLERS, PROTOCOL } from "./galaxia-calls.gen";

const KIT = readFileSync(
  path.resolve(import.meta.dirname, "../../../../application_layer/app_kit/js/galaxia.js"),
  "utf8",
);
const HOST = "http://127.0.0.1:4200";
const camel = (s: string) => s.replace(/_([a-z])/g, (_, c: string) => c.toUpperCase());

type Fn = (...a: unknown[]) => unknown;
type Obj = Record<string, Record<string, Fn>> & { protocol: string; instance: Record<string, unknown> };
type Posted = { ag: number; id?: number; op: string; args: Record<string, unknown>; stream?: boolean };
interface Frame {
  posted: Posted[];
  /** The page's answers, by call: what it answers each (a function of its args), unless it is asked to throw. */
  answers: Record<string, (a: Record<string, unknown>) => unknown>;
  push: (m: Record<string, unknown>) => void;
  Galaxia: { connect(): Promise<Obj> };
  AgApp: { connect(): Promise<Record<string, Record<string, Fn> & Record<string, unknown>>> };
}

/** The kit in a frame of the dashboard's page: what it posts kept, each call answered as `answers` says (else null). */
function frame(): Frame {
  const on: Record<string, (ev: unknown) => void> = {};
  const f = { posted: [] as Posted[], answers: {} as Frame["answers"] } as Frame;
  const parent = {
    postMessage(m: Posted, origin: string) {
      expect(origin).toBe(HOST); // never to another origin
      f.posted.push(m);
      if (m.id === undefined) return;
      const fn = f.answers[m.op];
      queueMicrotask(() => {
        try {
          f.push({ re: m.id, ok: true, value: fn ? fn(m.args) : null });
        } catch (e) {
          f.push({ re: m.id, ok: false, error: (e as Error).message });
        }
      });
    },
  };
  const win = { parent, addEventListener: (k: string, fn: (ev: unknown) => void) => (on[k] = fn) } as Record<
    string,
    unknown
  >;
  f.push = (m) => on.message({ source: parent, origin: HOST, data: { ag: 1, ...m } });
  f.answers._hello = () => ({
    protocol: PROTOCOL,
    instance: { app: "notes", label: "Notes", group: "g", id: "i1", title: "Notes", folder: null },
    attached: ["c1"],
    states: { c1: { status: "idle" } },
    native: false,
    spelling: true,
    selection: { gatherer: "g", channel: "c1" },
    theme: { mode: "dark", vars: { "--bg": "#000" } },
    actors: { gatherers: [], home_dir: "/h", cwd: "/w" },
  });
  new Function("window", "location", KIT)(win, { search: `?host=${encodeURIComponent(HOST)}` });
  f.Galaxia = win.Galaxia as Frame["Galaxia"];
  f.AgApp = win.AgApp as Frame["AgApp"];
  return f;
}
const calls = (f: Frame, op: string) => f.posted.filter((m) => m.op === op);
const tick = () => new Promise((r) => setTimeout(r, 0));

describe("the panel's galaxia object", () => {
  let f: Frame;
  let g: Obj;
  beforeEach(async () => {
    f = frame();
    g = await f.Galaxia.connect();
  });

  it("is bound to the instance, and speaks the definition's protocol", () => {
    expect(calls(f, "_hello")[0].args).toEqual({ protocol: PROTOCOL });
    expect(g.protocol).toBe(PROTOCOL);
    expect(g.instance).toMatchObject({ app: "notes", group: "g", id: "i1" });
  });

  it("has every call the definition gives a panel, by its name, and every handler it registers -- nothing more", () => {
    const want: Record<string, string[]> = {};
    for (const name of Object.keys(CALLS)) {
      const [part, what] = name.split(".");
      (want[part] ||= []).push(camel(what));
    }
    for (const h of Object.values(HANDLERS)) {
      const [part, what] = h.as.split(".");
      (want[part] ||= []).push(camel(what));
    }
    const parts = Object.keys(g).filter((k) => k !== "protocol" && k !== "instance");
    expect(parts.sort()).toEqual(Object.keys(want).sort());
    for (const [part, members] of Object.entries(want)) {
      expect(Object.keys(g[part]).sort(), part).toEqual(members.sort());
      for (const m of members) expect(typeof g[part][m], `${part}.${m}`).toBe("function");
    }
    expect(Object.keys(g)).not.toContain("api"); // the backend's own calls are not the panel's
    expect(CALLS["panels.tell"]).toBeUndefined();
  });

  it("is the definition's list, as the kit has it too", () => {
    const at = KIT.indexOf("const CALLS = {");
    const block = KIT.slice(at, KIT.indexOf("};", at) + 1);
    const kit = new Function(`${block}; return CALLS;`)() as Record<string, [string, string[], boolean]>;
    expect(Object.fromEntries(Object.entries(CALLS).map(([n, c]) => [n, [c.where, c.params, c.stream]]))).toEqual(kit);
  });

  it("posts each call by its name, its required parameters in order and its options by name", async () => {
    f.answers["agents.send"] = (a) => ({ channel: a.channel });
    expect(await g.agents.send("c1", "hi")).toEqual({ channel: "c1" });
    expect(calls(f, "agents.send")[0].args).toEqual({ channel: "c1", text: "hi" });
    await g.events.read(["notes.changed"], { after: 40, limit: undefined });
    expect(calls(f, "events.read")[0].args).toEqual({ types: ["notes.changed"], after: 40 });
    await g.docs.clearZone("/w/a.tex", "/w");
    expect(calls(f, "docs.clear_zone")[0].args).toEqual({ path: "/w/a.tex", root: "/w" });
    await g.ui.nativeRelease();
    expect(calls(f, "ui.native_release")).toHaveLength(1);
  });

  it("refuses a call given too little, too much, or an option it doesn't take, without asking the page", async () => {
    const n = f.posted.length;
    await expect(g.agents.send("c1")).rejects.toThrow("galaxia.agents.send: text required");
    await expect(g.agents.attach("c1", {}, 3)).rejects.toThrow(/arguments/);
    await expect(g.agents.start("go", { harnes: "codex" })).rejects.toThrow("no option harnes");
    expect(f.posted.length).toBe(n);
  });

  it("rejects with the page's refusal", async () => {
    f.answers["agents.interrupt"] = () => {
      throw new Error("Notes may not message its agents");
    };
    await expect(g.agents.interrupt("c1")).rejects.toThrow("Notes may not message its agents");
  });

  it("gives a stream's items as the page pushes them, to `for await` and to a function, and closes it", async () => {
    const got: unknown[] = [];
    const s = g.events.subscribe(["x"], { after: 3 }, (row: unknown) => got.push(row)) as unknown as {
      close(): void;
      done: Promise<unknown>;
    } & AsyncIterable<unknown>;
    const asked = calls(f, "events.subscribe")[0];
    expect(asked).toMatchObject({ stream: true, args: { types: ["x"], after: 3 } });
    const it = s[Symbol.asyncIterator]();
    f.push({ push: "item", stream: asked.id, value: { row_id: 4 } });
    expect(await it.next()).toEqual({ value: { row_id: 4 }, done: false });
    expect(got).toEqual([{ row_id: 4 }]);
    s.close();
    expect(calls(f, "_close")[0].args).toEqual({ stream: asked.id });
    expect(await s.done).toBeNull();
    f.push({ push: "item", stream: asked.id, value: { row_id: 5 } }); // after its end: none
    expect(got).toHaveLength(1);
  });

  it("ends a stream the page ends, with why", async () => {
    const s = g.docs.open("/w/a", "/w", 7) as unknown as { done: Promise<Error | null> };
    const asked = calls(f, "docs.open")[0];
    f.push({ push: "end", stream: asked.id, error: "not text" });
    expect((await s.done)?.message).toBe("not text");
  });

  it("gives the theme and the agent in focus as they are, then as they change", async () => {
    const themes: unknown[] = [];
    g.ui.theme((t: unknown) => themes.push(t));
    await tick();
    f.push({ push: "theme", value: { mode: "light", vars: { "--bg": "#fff" } } });
    expect(themes).toEqual([
      { mode: "dark", vars: { "--bg": "#000" } },
      { mode: "light", vars: { "--bg": "#fff" } },
    ]);
    expect(document.documentElement.style.getPropertyValue("--bg")).toBe("#fff");
    const messages: unknown[] = [];
    g.ui.onMessage((m: unknown) => messages.push(m));
    f.push({ push: "message", value: { hi: 1 } });
    expect(messages).toEqual([{ hi: 1 }]);
  });

  it("calls its handlers with their parameters, and holds one's calls until it is registered", async () => {
    f.push({ push: "handle", handler: "link", args: { form: "page/<id>", values: { id: "k" }, part: "b" } });
    const links: unknown[] = [];
    g.links.onOpen((...a: unknown[]) => links.push(a));
    expect(links).toEqual([["page/<id>", { id: "k" }, "b"]]);
    const opened: unknown[] = [];
    g.intents.on("open-file", (d: unknown) => opened.push(d));
    f.push({ push: "handle", handler: "intent", args: { kind: "open-file", data: { path: "/a" } } });
    f.push({ push: "handle", handler: "intent", args: { kind: "open-url", data: {} } }); // none registered: held
    expect(opened).toEqual([{ path: "/a" }]);
  });

  it("answers a tool its panel handles, and fails one it doesn't", async () => {
    g.tools.handle(
      "add",
      (args: unknown, caller: unknown) => `added ${JSON.stringify(args)} for ${JSON.stringify(caller)}`,
    );
    f.push({ push: "handle", handler: "panel_tool", call: "k1", args: { tool: "add", args: { x: 1 }, caller: {} } });
    f.push({ push: "handle", handler: "panel_tool", call: "k2", args: { tool: "nope", args: {}, caller: {} } });
    await tick();
    const [one, two] = calls(f, "_answer")
      .map((m) => m.args)
      .sort((a, b) => String(a.call).localeCompare(String(b.call)));
    expect(one).toEqual({
      call: "k1",
      handler: "panel_tool",
      result: { content: [{ type: "text", text: 'added {"x":1} for {}' }] },
    });
    expect(two).toMatchObject({ call: "k2", result: { isError: true } });
  });
});

describe("the old kit (AgApp.connect, deprecated), over the object", () => {
  let f: Frame;
  let ag: Awaited<ReturnType<Frame["AgApp"]["connect"]>>;
  beforeEach(async () => {
    f = frame();
    ag = await f.AgApp.connect();
  });
  type AnyFn = (...a: unknown[]) => unknown;
  const of = (o: unknown, k: string) => (o as Record<string, AnyFn>)[k];

  it("has what it had: the instance, the agents attached and their states, the theme, the selection, the actors", () => {
    expect([ag.app, ag.gatherer, ag.instance, ag.folder]).toEqual(["notes", "g", "i1", null]);
    expect((ag.agents as unknown as { attached: string[] }).attached).toEqual(["c1"]);
    expect(of(ag.agents, "state")("c1")).toEqual({ status: "idle" });
    expect((ag.theme as unknown as { current: unknown }).current).toMatchObject({ mode: "dark" });
    expect((ag.selection as unknown as { current: unknown }).current).toEqual({ gatherer: "g", channel: "c1" });
    expect((ag.actors as unknown as { current: unknown }).current).toMatchObject({ home_dir: "/h" });
    expect(calls(f, "agents.states")).toHaveLength(1); // kept as they change, by the object's stream
  });

  it("makes each of its calls as the object's", async () => {
    f.answers["agents.start"] = () => "c9";
    const asked: [() => unknown, string, Record<string, unknown>][] = [
      [() => of(ag.events, "read")({ types: ["a"], after: 2 }), "events.read", { types: ["a"], after: 2 }],
      [() => of(ag.events, "insert")([{ type: "x" }]), "events.insert", { events: [{ type: "x" }] }],
      [() => of(ag.tools, "call")("t"), "tools.call", { tool: "t", args: {} }],
      [() => of(ag.agents, "send")("c1", "hi"), "agents.send", { channel: "c1", text: "hi" }],
      [() => of(ag.agents, "transcript")("c1"), "agents.transcript", { channel: "c1", after: 0 }],
      [() => of(ag.agents, "focus")("c1"), "ui.focus", { channel: "c1" }],
      [() => of(ag.actors, "send")("c2", "yo"), "agents.send", { channel: "c2", text: "yo" }],
      [
        () => of(ag.actors, "start")({ harness: "codex", folder: "/w", text: "go" }),
        "agents.start",
        { text: "go", harness: "codex", folder: "/w", attach: false },
      ],
      [() => of(ag.actors, "show")("c2"), "ui.show", { channel: "c2" }],
      [() => of(ag.intents, "open")("open-url", { url: "u" }), "ui.intent", { kind: "open-url", data: { url: "u" } }],
      [() => of(ag.links, "open")("ag://notes/x"), "ui.link", { href: "ag://notes/x" }],
      [() => of(ag.notices, "send")({ title: "T", key: "k" }), "notices.send", { title: "T", key: "k" }],
      [() => of(ag.notices, "clear")("k"), "notices.clear", { which: "k" }],
      [() => of(ag.spelling, "check")("teh"), "ui.spelling_check", { word: "teh" }],
      [() => of(ag.native, "release")(), "ui.native_release", {}],
      [() => of(ag, "close")(), "ui.close", {}],
    ];
    for (const [call, op, args] of asked) {
      const before = calls(f, op).length;
      await call();
      expect(calls(f, op)[before]?.args, op).toEqual(args);
    }
    expect(await of(ag.actors, "start")({ harness: "codex", folder: "/w", text: "go" })).toEqual({ channel: "c9" });
  });

  it("subscribes, and stops, through the object's stream", () => {
    const rows: unknown[] = [];
    const stop = of(ag.events, "subscribe")(["x"], (r: unknown) => rows.push(r), { after: 5 }) as () => void;
    const asked = calls(f, "events.subscribe")[0];
    expect(asked.args).toEqual({ types: ["x"], after: 5 });
    f.push({ push: "item", stream: asked.id, value: { row_id: 6 } });
    expect(rows).toEqual([{ row_id: 6 }]);
    stop();
    expect(calls(f, "_close")[0].args).toEqual({ stream: asked.id });
  });

  it("is told of changes as it was: only after now, and links whole", async () => {
    const themes: unknown[] = [];
    of(ag.theme, "on")((t: unknown) => themes.push(t));
    await tick();
    expect(themes).toEqual([]); // not what is now
    f.push({ push: "theme", value: { mode: "light", vars: {} } });
    expect(themes).toEqual([{ mode: "light", vars: {} }]);
    const links: unknown[] = [];
    of(ag.links, "onOpen")((l: unknown) => links.push(l));
    const link = { href: "ag://notes/page/k", path: "page/k", part: "", values: { id: "k" }, form: "page/<id>" };
    f.push({ push: "handle", handler: "link", args: link });
    expect(links).toEqual([link]);
    const states: unknown[] = [];
    of(ag.agents, "onState")((s: unknown) => states.push(s));
    f.push({ push: "item", stream: calls(f, "agents.states")[0].id, value: { channel: "c1", state: null } });
    expect(of(ag.agents, "state")("c1")).toBeNull();
    expect(states).toEqual([{}]);
  });
});
