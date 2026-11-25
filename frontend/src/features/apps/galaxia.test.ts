// The panel kit (application_layer/app_kit/js/galaxia.js, served to each panel at /_galaxia/galaxia.js), loaded as a panel
// loads it, in a frame whose page and whose own connection to the dashboard this test plays: its `galaxia` object has
// the definition's calls and handlers (galaxia-calls.gen.ts, from galaxia_app's definition) -- each call for both sides
// over the panel's own connection, in galaxia_app's protocol, the page's (`ui`) by postMessage -- and the old kit's `ag`
// (AgApp.connect(), deprecated) makes each of its calls to the page as one of the definition's.
import { beforeEach, describe, expect, it } from "vitest";
import { CALLS, HANDLERS, PROTOCOL } from "./galaxia-calls.gen";
import { calls, camel, frame, KIT, sent, tick, type Frame, type Obj } from "./testing";

describe("the panel's galaxia object", () => {
  let f: Frame;
  let g: Obj;
  beforeEach(async () => {
    f = frame();
    g = await f.Galaxia.connect();
  });

  it("is bound to the instance, over its own connection, whose id the page is told", () => {
    expect(calls(f, "_hello")[0].args).toEqual({ protocol: PROTOCOL });
    expect(f.url).toBe("ws://127.0.0.1:51234/_galaxia/ws?gatherer=g&instance=i1");
    expect(calls(f, "_ready")[0].args).toEqual({ conn: "k1" });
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
    (want.agents ||= []).push("tell"); // the kit's own (galaxia.js's "THE KIT'S OWN")
    (want.events ||= []).push("on");
    const own = ["protocol", "instance", "request", "stream", "has"];
    const parts = Object.keys(g).filter((k) => !own.includes(k));
    expect(parts.sort()).toEqual(Object.keys(want).sort());
    for (const k of ["request", "stream", "has"])
      expect(typeof (g as unknown as Record<string, unknown>)[k]).toBe("function");
    for (const [part, members] of Object.entries(want)) {
      expect(Object.keys(g[part]).sort(), part).toEqual(members.sort());
      for (const m of members) expect(typeof g[part][m], `${part}.${m}`).toBe("function");
    }
    expect(CALLS["panels.tell"]).toBeUndefined(); // the backend's own calls are not the panel's
  });

  it("is the definition's list, as the kit has it too", () => {
    const at = KIT.indexOf("const CALLS = {");
    const block = KIT.slice(at, KIT.indexOf("};", at) + 1);
    const kit = new Function(`${block}; return CALLS;`)() as Record<string, [string, string[], boolean]>;
    expect(Object.fromEntries(Object.entries(CALLS).map(([n, c]) => [n, [c.where, c.params, c.stream]]))).toEqual(kit);
  });

  it("sends each call for both sides over its connection, by its name, its parameters in order, its options by name", async () => {
    f.served["agents.send"] = (a) => ({ channel: a.channel });
    expect(await g.agents.send("c1", "hi")).toEqual({ channel: "c1" });
    const [one] = sent(f, "agents.send");
    expect(one).toMatchObject({ call: "agents.send", args: { channel: "c1", text: "hi" } });
    expect(Number(one.id) % 2).toBe(1); // the panel's ids: odd
    await g.events.read(["notes.changed"], { after: 40, limit: undefined });
    expect(sent(f, "events.read")[0]).toMatchObject({
      id: Number(one.id) + 2,
      args: { types: ["notes.changed"], after: 40 },
    });
    await g.docs.clearZone("/w/a.tex", "/w");
    expect(sent(f, "docs.clear_zone")[0].args).toEqual({ path: "/w/a.tex", root: "/w" });
    expect(calls(f, "agents.send")).toHaveLength(0); // none of them to the page
  });

  it("asks the page what acts on the page", async () => {
    await g.ui.nativeRelease();
    await g.ui.focus("c1");
    expect(calls(f, "ui.native_release")).toHaveLength(1);
    expect(calls(f, "ui.focus")[0].args).toEqual({ channel: "c1" });
    expect(sent(f, "ui.focus")).toHaveLength(0);
  });

  it("carries bytes in a frame of their own after the message, and gives them back as bytes", async () => {
    await g.docs.edit("/w/a", "/w", new Uint8Array([1, 2, 3]));
    expect(sent(f, "docs.edit")[0].args).toEqual({ path: "/w/a", root: "/w", update: new Uint8Array([1, 2, 3]) });
    const items: unknown[] = [];
    g.docs.open("/w/a", "/w", 7, (it: unknown) => items.push(it));
    await tick();
    const asked = sent(f, "docs.open")[0];
    f.tell(
      { stream: asked.id, item: { event: "update", data: { update: { $bytes: [0, 2] } } } },
      new Uint8Array([9, 8]),
    );
    expect(items).toEqual([{ event: "update", data: { update: new Uint8Array([9, 8]) } }]);
  });

  it("refuses a call given too little, too much, or an option it doesn't take, without asking anyone", async () => {
    const n = f.sent.length;
    await expect(g.agents.send("c1")).rejects.toThrow("galaxia.agents.send: text required");
    await expect(g.agents.attach("c1", {}, 3)).rejects.toThrow(/arguments/);
    await expect(g.agents.start("go", { harnes: "codex" })).rejects.toThrow("no option harnes");
    expect(f.sent.length).toBe(n);
  });

  it("rejects with the dashboard's refusal, its kind kept", async () => {
    f.served["agents.interrupt"] = () => ({ error: "refused", message: "Notes may not message its agents" });
    await expect(g.agents.interrupt("c1")).rejects.toMatchObject({
      kind: "refused",
      message: "Notes may not message its agents",
    });
  });

  it("gives a stream's items as they come, to `for await` and to a function, and cancels it", async () => {
    const got: unknown[] = [];
    const s = g.events.subscribe(["x"], { after: 3 }, (row: unknown) => got.push(row)) as unknown as {
      close(): void;
      done: Promise<unknown>;
    } & AsyncIterable<unknown>;
    await tick();
    const asked = sent(f, "events.subscribe")[0];
    expect(asked.args).toEqual({ types: ["x"], after: 3 });
    const it = s[Symbol.asyncIterator]();
    f.tell({ stream: asked.id, item: { row_id: 4 } });
    expect(await it.next()).toEqual({ value: { row_id: 4 }, done: false });
    expect(got).toEqual([{ row_id: 4 }]);
    s.close();
    expect(f.sent.at(-1)).toEqual({ cancel: asked.id });
    expect(await s.done).toBeNull();
    f.tell({ stream: asked.id, item: { row_id: 5 } }); // after its end: none
    expect(got).toHaveLength(1);
  });

  it("ends a stream the dashboard ends, with why", async () => {
    const s = g.events.subscribe(["x"]) as unknown as { done: Promise<Error | null> };
    await tick();
    f.tell({ stream: sent(f, "events.subscribe")[0].id, error: "refused", message: "not types it may read" });
    expect((await s.done)?.message).toBe("not types it may read");
  });

  it("gives the theme and the agent in focus as they are, then as they change; its backend's word as it comes", async () => {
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
    await tick();
    f.tell({ stream: sent(f, "ui.on_message")[0].id, item: { hi: 1 } }); // over its connection
    expect(messages).toEqual([{ hi: 1 }]);
  });

  it("gives a native page's still pictures as the page pushes them, none before, and tells the page one drawn", async () => {
    const stills: unknown[] = [];
    g.ui.nativeStills((s: unknown) => stills.push(s));
    await tick();
    expect(stills).toEqual([]); // (no picture is now's: each comes as the desktop app sends it)
    f.push({ push: "still", value: { target: "T1", url: "data:image/png;base64,AA" } });
    f.push({ push: "still", value: { target: "T1", url: null } });
    expect(stills).toEqual([
      { target: "T1", url: "data:image/png;base64,AA" },
      { target: "T1", url: null },
    ]);
    expect(calls(f, "ui.native_stills")).toHaveLength(0); // the kit's own, from what the page pushes
    await g.ui.nativeDrawn("T1");
    expect(calls(f, "ui.native_drawn")[0].args).toEqual({ target: "T1" });
    expect(sent(f, "ui.native_drawn")).toHaveLength(0);
  });

  it("gives its group's actors as the page lists them, then as they change; to an app asking `actors` alone", async () => {
    const seen: unknown[] = [];
    g.ui.actors((a: unknown) => seen.push(a));
    await tick();
    const actor = { channel: "c1", name: { text: "Parser" }, status: ["idle", "Idle"] };
    f.push({
      push: "actors",
      value: {
        gatherers: [
          { name: "g", start_cwd: "/w/g", agents: [actor] },
          { name: "other", agents: [{ channel: "c9" }] },
        ],
        harnesses: [{ name: "claude", label: "Claude Code" }],
        home_dir: "/h",
        cwd: "/w",
      },
    });
    expect(seen).toEqual([
      { agents: [], harnesses: [], start_cwd: null, home_dir: "/h", cwd: "/w" },
      {
        agents: [actor],
        harnesses: [{ name: "claude", label: "Claude Code" }],
        start_cwd: "/w/g",
        home_dir: "/h",
        cwd: "/w",
      },
    ]);
    expect(calls(f, "ui.actors")).toEqual([]); // the kit's own: nothing asked of the page
    const other = frame();
    const hello = other.answers._hello;
    other.answers._hello = (a) => ({ ...(hello(a) as object), actors: null }); // an app not asking `actors`
    const g2 = await other.Galaxia.connect();
    const s = g2.ui.actors() as unknown as { done: Promise<Error | null> };
    expect((await s.done)?.message).toMatch(/may not see the group's actors/);
  });

  it("answers its handlers' calls over its connection, holding one's until it is registered", async () => {
    f.tell({ id: 2, call: "link", args: { form: "page/<id>", values: { id: "k" }, part: "b" } });
    const links: unknown[] = [];
    g.links.onOpen((...a: unknown[]) => links.push(a));
    await tick();
    expect(links).toEqual([["page/<id>", { id: "k" }, "b"]]);
    expect(f.sent.find((m) => m.reply === 2)).toEqual({ reply: 2, value: null });
    const opened: unknown[] = [];
    g.intents.on("open-file", (d: unknown) => opened.push(d));
    f.tell({ id: 4, call: "intent", args: { kind: "open-file", data: { path: "/a" } } });
    f.tell({ id: 6, call: "intent", args: { kind: "open-url", data: {} } }); // none registered: held
    await tick();
    expect(opened).toEqual([{ path: "/a" }]);
    expect(f.sent.find((m) => m.reply === 6)).toBeUndefined();
  });

  it("opens its connection again once it has gone, failing what it carried, the page told its new id", async () => {
    const said: unknown[] = [];
    g.ui.onMessage((m: unknown) => said.push(m));
    const waiting = g.agents.attached();
    f.drop();
    await expect(waiting).rejects.toMatchObject({ kind: "gone" }); // what it carried, failed
    await expect(g.agents.attached()).rejects.toMatchObject({ kind: "gone" }); // and what comes till it is back
    await new Promise((r) => setTimeout(r, 1100));
    expect(calls(f, "_ready").map((m) => m.args.conn)).toEqual(["k1", "k2"]);
    f.tell({ stream: sent(f, "ui.on_message").at(-1)!.id, item: { back: true } }); // its messages followed again
    expect(said).toEqual([{ back: true }]);
  });

  it("answers a tool its panel handles, and fails one it doesn't", async () => {
    g.tools.handle(
      "add",
      (args: unknown, caller: unknown) => `added ${JSON.stringify(args)} for ${JSON.stringify(caller)}`,
    );
    f.tell({ id: 8, call: "panel_tool", args: { tool: "add", args: { x: 1 }, caller: {} } });
    f.tell({ id: 10, call: "panel_tool", args: { tool: "nope", args: {}, caller: {} } });
    await tick();
    expect(f.sent.find((m) => m.reply === 8)).toEqual({
      reply: 8,
      value: { content: [{ type: "text", text: 'added {"x":1} for {}' }] },
    });
    expect(f.sent.find((m) => m.reply === 10)).toMatchObject({ value: { isError: true } });
  });
});

describe("the old kit (AgApp.connect, deprecated)", () => {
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
    expect(calls(f, "agents.states")).toHaveLength(1); // kept as they change, by the page's stream
  });

  it("asks the page each of its calls, as one of the definition's", async () => {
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
    expect(f.sent.filter((m) => m.call && !String(m.call).startsWith("ui."))).toEqual([]); // none over the connection
  });

  it("subscribes, and stops, through the page's stream", () => {
    const rows: unknown[] = [];
    const stop = of(ag.events, "subscribe")(["x"], (r: unknown) => rows.push(r), { after: 5 }) as () => void;
    const asked = calls(f, "events.subscribe")[0];
    expect(asked.args).toEqual({ types: ["x"], after: 5 });
    f.push({ push: "item", stream: asked.id, value: { row_id: 6 } });
    expect(rows).toEqual([{ row_id: 6 }]);
    stop();
    expect(calls(f, "_close")[0].args).toEqual({ stream: asked.id });
  });

  it("is told of changes as it was: only after now; links whole, and its backend's word, over the connection", async () => {
    const themes: unknown[] = [];
    of(ag.theme, "on")((t: unknown) => themes.push(t));
    await tick();
    expect(themes).toEqual([]); // not what is now
    f.push({ push: "theme", value: { mode: "light", vars: {} } });
    expect(themes).toEqual([{ mode: "light", vars: {} }]);
    const links: unknown[] = [];
    of(ag.links, "onOpen")((l: unknown) => links.push(l));
    const link = { href: "ag://notes/page/k", path: "page/k", part: "", values: { id: "k" }, form: "page/<id>" };
    f.tell({ id: 2, call: "link", args: link });
    await tick();
    expect(links).toEqual([link]);
    const said: unknown[] = [];
    of(ag, "onMessage")((m: unknown) => said.push(m));
    await tick();
    f.tell({ stream: sent(f, "ui.on_message")[0].id, item: { kept: true } });
    expect(said).toEqual([{ kept: true }]);
    const states: unknown[] = [];
    of(ag.agents, "onState")((s: unknown) => states.push(s));
    f.push({ push: "item", stream: calls(f, "agents.states")[0].id, value: { channel: "c1", state: null } });
    expect(of(ag.agents, "state")("c1")).toBeNull();
    expect(states).toEqual([{}]);
  });
});
