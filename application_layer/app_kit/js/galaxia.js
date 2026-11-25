/* The panel kit: what an app's panel runs to talk to Galaxia (application_layer/app_kit/DESIGN.md, "Panels"). Served to
every panel on its own origin at /_galaxia/galaxia.js (and at /_ag/galaxia.js and /_ag/app.js, its old names), its
types at /_galaxia/galaxia.d.ts.

The panel is a page on the app's own origin -- http://127.0.0.1:<its port>, a port of the app's own, kept for it in the
home (application_layer/dashboard/app_ports.py) -- in an iframe of the dashboard's page. It loads this file and connects:

    <script src="/_galaxia/galaxia.js"></script>
    const galaxia = await Galaxia.connect();      // bound to the instance the panel shows: galaxia.instance

THE OBJECT has the calls of the backend's `galaxia.at(instance)`, with the same names, as galaxia_app's definition gives
them once (application_layer/galaxia_app/galaxia_app/definition.py: those whose `where` is "both" or "panel"); its types
are galaxia.d.ts. Its list of calls below is generated from the definition (frontend/scripts/gen-kit.mjs).

  - Names: the definition's, camelCase where it has snake_case -- `ui.native_place` is `galaxia.ui.nativePlace`,
    `docs.clear_zone` is `galaxia.docs.clearZone`, `links.on_open` is `galaxia.links.onOpen`.
  - Arguments: a call's required parameters, in the definition's order; then its optional ones, by name, in one object:
    `galaxia.agents.send(channel, text)`, `galaxia.events.read(["notes.changed"], { after: 40 })`,
    `galaxia.agents.start("Look at this", { harness: "codex", attach: false })`.
  - Answers: a promise of what the call answers, rejected with why it was refused (its error's `kind`: "refused",
    "not_found", "invalid", "gone"), or after a wait of the page's: 30 s.
  - Streams: a call the definition answers with a stream (`events.subscribe`, `agents.states`, `docs.open`,
    `ui.selection`, `ui.theme`, `ui.actors`, `ui.on_message`, `ui.native_stills`) returns a stream: `for await (const
    item of stream)`, or `stream.on(fn)` -- a function as the call's last argument is the same -- and `stream.close()`;
    `stream.done` settles once it has ended. `ui.selection`, `ui.theme` and `ui.actors` give what is now first, then
    each change.
  - Bytes: a "bytes" parameter or item (a Yjs update) is a Uint8Array.

    galaxia.agents      attached, list, attach, detach, state, states, send, answer, interrupt, transcript, start
    galaxia.events      read, subscribe, insert
    galaxia.tools       call -- and handle(name, fn): a tool its manifest says the panel answers, fn(args, caller)
                        returning text, {content, isError}, or a promise of either
    galaxia.notices     send, clear -- and onOpen(fn): fn(where, id), the user clicked one of this instance's
    galaxia.docs        the files shared live (capability docs): listing, about, create, files, open, edit, aware, hold,
                        state, view, put, save, settle, clearZone, branches, approve, decide, changes, writers
    galaxia.intents     on(kind, fn): fn(data), the page asks the panel for something (open-file, open-url, ...)
    galaxia.links       onOpen(fn): fn(form, values, part), a link to something in this app (`ag://<app>/<path>#<part>`,
                        of a form its manifest's [[links]] lists) clicked: the panel shown first, then told
    galaxia.ui          the page in front of the user, the panel's alone: selection, theme, actors (the group's, as
                        the dashboard's list shows them: capability actors), focus, show, onMessage (what the backend's
                        panels.tell sends), intent, link, nativePlace, nativeRelease, nativeStills, nativeDrawn (a
                        native page over the panel, in the desktop app: where it goes, its still picture while something
                        covers it), spellingCheck, spellingLearn, close, requestFocus (the keyboard: the page focuses
                        the panel's frame, which a frame's own script can't do in every browser)

A handler's call that comes before the panel has registered one for it is held, and given once it has (a link clicked
that opened the panel, say); a tool's call with no handler fails at once.

THE KIT'S OWN, over the definition's calls (1.2):

    galaxia.request(path, body?, {method, query, keepalive})   its backend's /api/<path> for this instance, its JSON
                        answer (body: sent as JSON, POST unless `method` says -- a Blob, an ArrayBuffer or a typed
                        array sent as it is, its type the Blob's: a raw route's); a non-2xx answer rejects with an
                        Error whose `kind` and `message` are the backend's ({"error": kind, "message"}), and `status`
    galaxia.stream(path, query?)    its backend's Response.stream: a stream of {head, data} (data a Uint8Array, or null),
                        over an HTTP connection of its own (never the panel's calls'); `for await`, .on(fn), .close()
    galaxia.has(name)   whether this dashboard serves the call here: the panel's connection's (its hello), and the
                        page's `ui` calls (the page's hello: the desktop app's native views and spelling where it is)
    galaxia.agents.tell(text, {channel, source, author, timestamp, id})   a context_stream to the agent `channel`, or
                        to each attached one: `source` (the app's label) its stream; `timestamp` its time (now), `id`
                        its id (one told again stored once)
    galaxia.events.on(types, fn, {channel, after})   fn(event) for each event of `types`, those so far first, then each
                        as it is stored -- its place kept, subscribed again whenever the panel's connection opens again
                        -> {close(), position}

TWO WAYS OUT. The panel's own connection: one WebSocket to its own origin, /_galaxia/ws?gatherer=..&instance=..
(application_layer/dashboard/api/panel_socket.py), speaking galaxia_app's protocol as an app's backend does over its
stdin and stdout (protocol.py: JSON text frames, a message's bytes in the binary frame after it, ids both ways --
the panel's odd -- streams, cancel). Every call whose `where` is "both", `ui.on_message`, and every handler's call
(`panel_tool`, `intent`, `link`, `notice_opened`) go over it, checked and served as the backend's are. The rest of `ui`
acts on the page in front of the user, so it goes to the page around the panel, by postMessage to the dashboard's
origin only (frontend/src/features/apps/host.ts).

`AgApp.connect()` and its `ag` object, the kit before this one, still work as they did: DEPRECATED, for the panels
written against them until each moves to `Galaxia`. Their calls go to the page, which answers them as the
dashboard's routes do (frontend/src/features/apps/calls.ts); their handlers and the backend's messages come over the
panel's connection, as the object's do. What it has that the definition has not: `ag.actors` (the dashboard's whole
list, in its own shape), `ag.native.show(el, target)` (a native page kept over an element, which it reports with
ui.nativePlace), `ag.links.href`, `ag.context` and `ag.api` (fetch on the panel's own origin).

Esc, and keys with Ctrl or ⌘ the panel leaves unhandled, go on to the page, as they would outside the frame. A press in
the panel is told to the page too, which closes what floats over it (a menu, Settings), as a press outside the frame
would. The page draws a × over the panel's top right corner (its panel closed, the app left open): a bar along the
panel's top keeps var(--ag-corner) clear at its right end, which this file sets on :root. */
(function () {
  "use strict";
  // ---- generated from galaxia_app's definition by frontend/scripts/gen-kit.mjs (`pnpm gen:kit`): not edited by hand
  const PROTOCOL = "1.2";
  // each call a panel makes: [where, its parameters in order ("?": optional), answered by a stream]
  const CALLS = {
    "agents.attached": ["both", [], false],
    "agents.list": ["both", ["all?"], false],
    "agents.harnesses": ["both", [], false],
    "agents.attach": ["both", ["channel"], false],
    "agents.detach": ["both", ["channel"], false],
    "agents.state": ["both", ["channel"], false],
    "agents.states": ["both", ["all?"], true],
    "agents.send": ["both", ["channel","text"], false],
    "agents.answer": ["both", ["channel","call","choice"], false],
    "agents.interrupt": ["both", ["channel"], false],
    "agents.transcript": ["both", ["channel","after?"], false],
    "agents.start": ["both", ["text","name?","harness?","model?","folder?","attach?"], false],
    "events.read": ["both", ["types","after?","channel?","limit?"], false],
    "events.subscribe": ["both", ["types","after?","channel?"], true],
    "events.insert": ["both", ["events","channel?"], false],
    "tools.call": ["both", ["tool","args"], false],
    "notices.send": ["both", ["title","text?","key?","show?","where?"], false],
    "notices.clear": ["both", ["which"], false],
    "docs.listing": ["both", ["dir","root","since?"], false],
    "docs.about": ["both", ["path","root"], false],
    "docs.create": ["both", ["path","root","folder?"], false],
    "docs.files": ["both", ["dir","root"], false],
    "docs.open": ["both", ["path","root","client","hold?"], true],
    "docs.edit": ["both", ["path","root","update"], false],
    "docs.aware": ["both", ["path","root","update"], false],
    "docs.hold": ["both", ["path","root","how"], false],
    "docs.state": ["both", ["path","root"], false],
    "docs.view": ["both", ["path","root","channel?"], false],
    "docs.put": ["both", ["path","root","seen","wanted","by","how"], false],
    "docs.save": ["both", ["path","root"], false],
    "docs.settle": ["both", ["path","root","conflict","take","text?","theirs?","mine?"], false],
    "docs.clear_zone": ["both", ["path","root"], false],
    "docs.branches": ["both", ["root"], false],
    "docs.approve": ["both", ["session","on"], false],
    "docs.decide": ["both", ["session","path","take"], false],
    "docs.changes": ["both", ["channel","path","since","cwd?"], false],
    "docs.writers": ["both", ["dirs","since"], false],
    "settings.get": ["both", [], false],
    "ui.selection": ["panel", [], true],
    "ui.actors": ["panel", [], true],
    "ui.theme": ["panel", [], true],
    "ui.focus": ["panel", ["channel"], false],
    "ui.show": ["panel", ["channel"], false],
    "ui.on_message": ["panel", [], true],
    "ui.intent": ["panel", ["kind","data?"], false],
    "ui.link": ["panel", ["href"], false],
    "ui.native_place": ["panel", ["place"], false],
    "ui.native_release": ["panel", [], false],
    "ui.native_stills": ["panel", [], true],
    "ui.native_drawn": ["panel", ["target"], false],
    "ui.spelling_check": ["panel", ["word"], false],
    "ui.spelling_learn": ["panel", ["word"], false],
    "ui.close": ["panel", [], false],
    "ui.request_focus": ["panel", [], false],
  };
  // each handler a panel registers: [what registers it, the parameter it is registered for, its parameters,
  // whether it answers]
  const HANDLERS = {
    panel_tool: ["tools.handle", "tool", ["tool","args","caller"], true],
    settings_changed: ["settings.on_change", null, ["settings"], false],
    notice_opened: ["notices.on_open", null, ["where","id"], false],
    intent: ["intents.on", "kind", ["kind","data"], false],
    link: ["links.on_open", null, ["form","values","part?"], false],
  };
  // ---- end of what is generated

  const params = new URLSearchParams(location.search);
  const HOST = params.get("host") || ""; // the dashboard's origin: the only one listened to, and posted to
  const BOUND = { gatherer: params.get("gatherer") || "", instance: params.get("instance") || "" };
  // what the page's × covers at the panel's top right (frontend/src/features/apps/apps.css's .app-x: 28px, 6px in, and a
  // 6px gap), the same × as an actor pane's
  document.documentElement.style.setProperty("--ag-corner", "40px");
  const camel = (s) => s.replace(/_([a-z])/g, (_, c) => c.toUpperCase());
  const major = (p) => String(p || "").split(".")[0];
  const failure = (kind, message) => Object.assign(new Error(message || kind), { kind: kind || "error" });

  // How long a call waits for the page's answer, in ms, before it fails: a page reloaded or gone between the call and
  // its answer never answers it. Each is longer than the page's own longest wait for it: a tool the app's panel answers
  // waits 30 s for a panel to be open and 120 s for its answer (application_layer/dashboard/app_host.py's PAGE_WAIT,
  // TOOL_WAIT); starting an agent or sending it a message waits on its terminal.
  const WAITS = { "tools.call": 180000, "agents.start": 60000, "agents.send": 60000, "agents.answer": 60000,
                  "agents.transcript": 60000 };
  const WAIT = 30000;

  // ---------------------------------------------------------------- the page: postMessage

  let seq = 0;
  const waiting = new Map(); // a call's id -> {resolve, reject}
  const opened = new Map(); // a stream the page answers, by its call's id -> {item, end}
  const post = (m) => window.parent.postMessage({ ag: 1, ...m }, HOST);

  /** A call of the page's (`op`: a definition call's name, or the kit's own, "_..."): its answer. */
  function ask(op, args, stream) {
    const id = ++seq;
    const ms = WAITS[op] || WAIT;
    const promise = new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        if (waiting.delete(id)) reject(new Error(`${op}: the dashboard did not answer in ${ms / 1000} s`));
      }, ms);
      const settle = (fn) => (v) => { clearTimeout(timer); fn(v); };
      waiting.set(id, { resolve: settle(resolve), reject: settle(reject) });
    });
    post({ id, op, args: args || {}, ...(stream ? { stream: true } : {}) });
    return { id, promise };
  }
  const call = (op, args) => ask(op, args).promise;

  // ---------------------------------------------------------------- streams: a call answered by items until it ends

  function makeStream(start) {
    const each = new Set(), queues = new Set();
    let ended = false, failed = null, settle;
    const done = new Promise((resolve) => { settle = resolve; });
    let stop = null;
    const s = {
      on(fn) { if (typeof fn === "function") each.add(fn); return s; },
      close() { if (end(null) && stop) stop(); },
      get done() { return done; },
      [Symbol.asyncIterator]() {
        const q = { items: [], wake: null };
        queues.add(q);
        const next = () => {
          if (q.items.length) return Promise.resolve({ value: q.items.shift(), done: false });
          if (ended) { queues.delete(q); return failed ? Promise.reject(failed) : Promise.resolve({ value: undefined, done: true }); }
          return new Promise((resolve) => { q.wake = () => { q.wake = null; resolve(next()); }; });
        };
        return { next, return() { queues.delete(q); s.close(); return Promise.resolve({ value: undefined, done: true }); } };
      },
    };
    function item(v) {
      if (ended) return;
      for (const fn of each) {
        try { fn(v); } catch (e) { setTimeout(() => { throw e; }); }      // one listener's error stops none of the rest
      }
      for (const q of queues) { q.items.push(v); if (q.wake) q.wake(); }
    }
    function end(error) {
      if (ended) return false;
      ended = true;
      failed = error || null;
      settle(failed);
      for (const q of queues) if (q.wake) q.wake();
      return true;
    }
    stop = start(item, end) || null;
    return s;
  }

  /** A stream the page answers (the old kit's): its items pushed as they come, until either side ends it. */
  const pageStream = (op, args) => makeStream((item, end) => {
    const { id, promise } = ask(op, args, true);
    opened.set(id, { item, end: (error) => { opened.delete(id); end(error ? new Error(error) : null); } });
    promise.catch((e) => { if (opened.delete(id)) end(e); });
    return () => { if (opened.delete(id)) post({ op: "_close", args: { stream: id } }); };
  });

  // what comes on its own, kept: the theme, the agent in focus and the group's actors (the page's), the backend's
  // messages (over the panel's connection, one stream for all, opened again with it), a native page's still pictures
  // (the page's, from the desktop app)
  const local = { "ui.theme": new Set(), "ui.selection": new Set(), "ui.actors": new Set(), "ui.on_message": new Set(),
                  "ui.native_stills": new Set() };
  const now = { "ui.theme": null, "ui.selection": null, "ui.actors": null };
  const localStream = (op) => makeStream((item, end) => {
    if (op === "ui.actors" && !kit.actorsAllowed) {                 // (the page tells only an app asking `actors`)
      queueMicrotask(() => end(failure("refused", `${info ? info.label : "this app"} may not see the group's actors`)));
      return null;
    }
    if (op in now) queueMicrotask(() => item(now[op]));            // what is now, first
    local[op].add(item);
    return () => local[op].delete(item);
  });
  /** The group's actors, from the dashboard's whole list as the page pushes it (the old kit's ag.actors): ui.actors'
   * items -- {agents, harnesses, start_cwd, home_dir, cwd}. */
  function groupActors(all) {
    if (!all) return null;
    const g = (all.gatherers || []).find((x) => x.name === (info && info.group)) || {};
    return { agents: g.agents || [], harnesses: all.harnesses || [], start_cwd: g.start_cwd || null,
             home_dir: all.home_dir || "", cwd: all.cwd || "" };
  }
  const tellLocal = (op, v) => { if (op in now) now[op] = v; for (const fn of [...local[op]]) fn(v); };

  // ---------------------------------------------------------------- the panel's own connection: a WebSocket

  const BYTES = "$bytes";
  /** A message as it goes: its JSON, each Uint8Array in it {"$bytes": [offset, length]} into the one blob after it. */
  function pack(message) {
    const parts = [];
    let size = 0;
    const walk = (v) => {
      if (v instanceof ArrayBuffer) v = new Uint8Array(v);
      if (ArrayBuffer.isView(v)) {
        const b = new Uint8Array(v.buffer, v.byteOffset, v.byteLength);
        parts.push(b);
        size += b.length;
        return { [BYTES]: [size - b.length, b.length] };
      }
      if (Array.isArray(v)) return v.map(walk);
      if (v && typeof v === "object") return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, walk(x)]));
      return v;
    };
    const value = walk(message);
    if (!size) return [value, null];
    const blob = new Uint8Array(size);
    let at = 0;
    for (const p of parts) { blob.set(p, at); at += p.length; }
    return [{ ...value, bytes: size }, blob];
  }
  function unpack(value, blob) {
    const walk = (v) => {
      if (Array.isArray(v)) return v.map(walk);
      if (v && typeof v === "object") {
        const keys = Object.keys(v);
        if (keys.length === 1 && Array.isArray(v[BYTES]) && v[BYTES].length === 2)
          return blob.slice(v[BYTES][0], v[BYTES][0] + v[BYTES][1]);
        return Object.fromEntries(keys.map((k) => [k, walk(v[k])]));
      }
      return v;
    };
    return walk(value);
  }

  let sock = null;
  let panelId = "";              // the panel's connection's id, as the dashboard names it (panels.on_open's `panel`)
  let socketCalls = null;        // the calls the connection serves, as its hello says
  let pageCalls = null;          // the `ui` calls the page serves, as its hello says
  const sockOpened = new Set();  // each told once the connection opens (again): events.on's
  const sockWaiting = new Map(); // a call's id -> {resolve, reject, stream?}
  const sockStreams = new Map(); // a stream answered over it, by its call's id -> {item, end}
  let sockSeq = -1; // the panel's ids: odd
  function sockSend(message) {
    const [value, blob] = pack(message);
    sock.send(JSON.stringify(value));
    if (blob) sock.send(blob);
  }
  /** A call over the connection: its answer; or, `stream`, its items to `onItem` once it is one, until `onEnd`. */
  function sockAsk(name, args, stream) {
    const id = (sockSeq += 2);
    const promise = new Promise((resolve, reject) => {
      if (!sock || sock.readyState !== 1) return reject(failure("gone", `${name}: the panel's connection is closed`));
      sockWaiting.set(id, { resolve, reject, stream: stream || null });
      sockSend({ id, call: name, args: args || {} });
    });
    return { id, promise };
  }
  const sockStream = (name, args) => makeStream((item, end) => {
    const { id, promise } = sockAsk(name, args, { item, end });
    promise.catch((e) => end(e));
    return () => {
      sockStreams.delete(id);
      sockWaiting.delete(id);
      if (sock && sock.readyState === 1) sockSend({ cancel: id });
    };
  });
  function sockTake(m) {
    if (m.reply !== undefined) {
      const w = sockWaiting.get(m.reply);
      if (!w) return;
      sockWaiting.delete(m.reply);
      if (m.error) return w.reject(failure(m.error, m.message));
      if (m.stream && w.stream) sockStreams.set(m.reply, w.stream);
      return w.resolve(m.stream ? null : m.value);
    }
    if (m.stream !== undefined) {
      const s = sockStreams.get(m.stream);
      if (!s) return;
      if ("item" in m) return s.item(m.item);
      sockStreams.delete(m.stream);
      return s.end(m.error ? failure(m.error, m.message) : null);
    }
    if (m.id !== undefined && m.call) {                              // a handler's call: answered
      handle(String(m.call), m.args || {}).then(
        (value) => sockSend({ reply: m.id, value: value === undefined ? null : value }),
        (e) => sockSend({ reply: m.id, error: (e && e.kind) || "error", message: String((e && e.message) || e) }));
    }
  }
  function sockGone(why) {
    const e = failure("gone", why);
    for (const w of sockWaiting.values()) w.reject(e);
    sockWaiting.clear();
    for (const s of sockStreams.values()) s.end(e);
    sockStreams.clear();
  }
  /** The panel's connection opened, its hellos exchanged: its id, as the dashboard names it to the page. */
  function openSocket() {
    return new Promise((resolve, reject) => {
      const q = new URLSearchParams(BOUND);
      const ws = new WebSocket(`${location.origin.replace(/^http/, "ws")}/_galaxia/ws?${q}`);
      ws.binaryType = "arraybuffer";
      let hello = false, held = null;
      ws.onopen = () => ws.send(JSON.stringify({ hello: { protocol: PROTOCOL, library: "galaxia-panel-kit" } }));
      ws.onmessage = (ev) => {
        let m;
        if (typeof ev.data !== "string") {                         // a message's bytes, after it
          if (!held) return;
          m = unpack(held, new Uint8Array(ev.data));
          held = null;
        } else {
          try { m = JSON.parse(ev.data); } catch { return; }
          if (m && m.bytes) { delete m.bytes; held = m; return; }
          if (ev.data.includes(`"${BYTES}"`)) m = unpack(m, new Uint8Array(0));   // its bytes all empty: no frame after it
        }
        if (!hello) {
          hello = true;
          const h = (m && m.hello) || {};
          if (h.refused || major(h.protocol) !== major(PROTOCOL))
            return reject(new Error(h.refused || `the dashboard speaks protocol ${h.protocol}, this panel's kit ${PROTOCOL}`));
          sock = ws;
          socketCalls = Array.isArray(h.calls) ? h.calls.map(String) : null;
          return resolve(String(h.conn || ""));
        }
        sockTake(m);
      };
      ws.onclose = () => {
        if (!hello) reject(new Error("the panel's connection to the dashboard was refused"));
        if (sock === ws) { sock = null; panelId = ""; sockGone("the panel's connection to the dashboard closed"); reopen(1000); }
      };
    });
  }
  /** The connection's own uses of it, each time it opens: the page told its id (to hand the panel what it asks of
   * it), and the backend's messages followed, for every ui.on_message stream. */
  async function onOpen_(conn) {
    panelId = conn;
    await call("_ready", { conn });
    sockAsk("ui.on_message", {}, { item: (v) => tellLocal("ui.on_message", v), end: () => {} }).promise.catch(() => {});
    for (const fn of [...sockOpened]) fn();
  }
  /** The connection opened again once it has gone (the dashboard restarted, say), as the page's own streams are:
   * the calls and streams it carried failed, its id new. */
  function reopen(ms) {
    setTimeout(() => {
      openSocket().then(onOpen_, () => reopen(Math.min(ms * 2, 10000)));
    }, ms);
  }

  // ---------------------------------------------------------------- handlers: what Galaxia asks of the panel

  const registered = new Map(); // a handler's name -> Map(key -> [{fn, raw}]); key "" for a handler of no key
  const held = new Map();       // a handler's name -> its calls with none registered for them yet: [{args, done}]
  const keyOf = (name, args) => (HANDLERS[name][1] ? String(args[HANDLERS[name][1]]) : "");
  function register(name, key, fn, raw) {
    if (typeof fn !== "function") throw new TypeError(`${HANDLERS[name][0]}: a function, please`);
    if (!registered.has(name)) registered.set(name, new Map());
    const byKey = registered.get(name);
    const k = key || "";
    if (HANDLERS[name][3]) byKey.set(k, [{ fn, raw }]);            // one answers: the last registered
    else byKey.set(k, [...(byKey.get(k) || []), { fn, raw }]);
    const waited = held.get(name) || [];
    held.set(name, waited.filter((h) => keyOf(name, h.args) !== k));
    for (const h of waited) if (keyOf(name, h.args) === k) handle(name, h.args).then(h.done, h.done);
  }
  /** What a handler is given: its parameters in the definition's order, less the one it was registered for. */
  function given(name, args) {
    const [, key, ps] = HANDLERS[name];
    return ps.map((p) => p.replace(/\?$/, "")).filter((p) => p !== key).map((p) => args[p]);
  }
  /** A handler's call: its answer (a tool's result), or null once each handler registered for it was given it. */
  async function handle(name, args) {
    const def = HANDLERS[name];
    if (!def) throw failure("not_found", `${name}: no handler of a panel's`);
    const fns = (registered.get(name) || new Map()).get(keyOf(name, args)) || [];
    if (!def[3]) {                                                 // told, not asked: each registered one, or held
      if (!fns.length) return new Promise((done) => {
        if (!held.has(name)) held.set(name, []);
        held.get(name).push({ args, done: () => done(null) });
      });
      for (const { fn, raw } of fns) {
        try { await (raw ? fn(args) : fn(...given(name, args))); } catch (e) { setTimeout(() => { throw e; }); }
      }
      return null;
    }
    try {
      if (!fns.length) throw new Error(`${keyOf(name, args)}: this panel answers no such ${def[1] || name}`);
      const { fn, raw } = fns[0];
      const got = await (raw ? fn(args) : fn(...given(name, args)));
      return name === "panel_tool" ? toolResult(got) : got;
    } catch (e) {
      if (name !== "panel_tool") throw e;
      return { content: [{ type: "text", text: String((e && e.message) || e) }], isError: true };
    }
  }
  const toolResult = (got) => typeof got === "string" ? { content: [{ type: "text", text: got }] }
    : got && Array.isArray(got.content) ? got : { content: [{ type: "text", text: JSON.stringify(got) }] };

  // ---------------------------------------------------------------- the object

  let info = null;
  const kit = { attached: [], states: {}, actors: null, actorsAllowed: false, native: false, spelling: false,
                on: { attached: new Set(), actors: new Set() } };

  /** A call of the definition's as the object's member: over the panel's connection where it is "both" (and
   * ui.on_message); to the page where it is the page's (`viaPage`, and the old kit's every call). */
  function bound(name, def, viaPage) {
    const [where, ps, stream] = def;
    const required = ps.filter((p) => !p.endsWith("?"));
    const optional = ps.filter((p) => p.endsWith("?")).map((p) => p.slice(0, -1));
    const js = `galaxia.${name.split(".")[0]}.${camel(name.split(".")[1])}`;
    const socket = !viaPage && where === "both";
    return function (...got) {
      const each = stream && typeof got[got.length - 1] === "function" ? got.pop() : null;
      let args = null, wrong = null;
      if (got.length < required.length) wrong = `${js}: ${required.slice(got.length).join(", ")} required`;
      else if (got.length > required.length + (optional.length ? 1 : 0)) wrong = `${js}: ${got.length} arguments, it takes ${required.length}${optional.length ? " and its options" : ""}`;
      else {
        args = {};
        required.forEach((p, i) => { args[p] = got[i]; });
        const opts = got[required.length];
        if (opts !== undefined && opts !== null) {
          if (typeof opts !== "object" || Array.isArray(opts)) wrong = `${js}: its options as an object {${optional.join(", ")}}`;
          else for (const [k, v] of Object.entries(opts)) {
            if (!optional.includes(k)) wrong = `${js}: no option ${k}${optional.length ? ` (${optional.join(", ")})` : ""}`;
            else if (v !== undefined) args[k] = v;
          }
        }
      }
      if (wrong) {
        if (stream) throw new TypeError(wrong);
        return Promise.reject(new TypeError(wrong));
      }
      if (!stream) return socket ? sockAsk(name, args).promise : call(name, args);
      const s = name in local ? localStream(name) : socket ? sockStream(name, args) : pageStream(name, args);
      return each ? s.on(each) : s;
    };
  }

  /** The object: each call bound as `bound` binds it; its handlers' registrations; and the kit's own. */
  function build(viaPage) {
    const o = { get protocol() { return PROTOCOL; }, get instance() { return info; }, request, stream: frames, has };
    for (const [name, def] of Object.entries(CALLS)) {
      const [part, what] = name.split(".");
      if (!o[part]) o[part] = {};
      o[part][camel(what)] = bound(name, def, viaPage);
    }
    for (const [name, [as, key]] of Object.entries(HANDLERS)) {
      const [part, what] = as.split(".");
      if (!o[part]) o[part] = {};
      o[part][camel(what)] = key ? (k, fn) => register(name, String(k), fn, false) : (fn) => register(name, "", fn, false);
    }
    o.agents.tell = (text, opts) => tell(o, text, opts);
    o.events.on = (types, fn, opts) => follow(o, types, fn, opts);
    for (const part of Object.keys(o)) if (typeof o[part] === "object" && o[part]) Object.freeze(o[part]);
    return Object.freeze(o);
  }

  // ---------------------------------------------------------------- the kit's own: requests, frames, has, tell, on

  /** Its backend's /api/<path>, for this panel's instance: its query, then the instance (`gatherer`, `instance`: the
   * dashboard's own keys); the panel's connection named in a header (X-Galaxia-Panel: its id, as panels.on_open gave
   * it). A URL put in the page (an <img>'s, a link's) names the instance in its path instead: /api/w/<group>/<id>/... */
  function apiUrl(path, query) {
    const g = (info && info.group) || BOUND.gatherer, id = (info && info.id) || BOUND.instance;
    const [rest, own] = String(path || "").replace(/^\/+/, "").replace(/^api\//, "").split(/\?(.*)/s);
    const q = new URLSearchParams(own || "");
    for (const [k, v] of Object.entries(query || {})) if (v !== undefined && v !== null) q.set(k, String(v));
    q.set("gatherer", g);
    q.set("instance", id);
    return `/api/${rest}?${q}`;
  }
  const panelHeaders = () => (panelId ? { "X-Galaxia-Panel": panelId } : {});
  /** A failed answer as an Error: the backend's {"error": kind, "message"} -- or an older {"error": message} -- its
   * kind by its status where it names none. */
  function failed(status, got, text) {
    const byStatus = { 400: "invalid", 403: "refused", 404: "not_found", 405: "invalid", 409: "busy", 410: "gone",
                       502: "gone", 504: "timeout" }[status] || "error";
    const named = got && typeof got === "object" && typeof got.error === "string";
    const kind = named && got.message !== undefined ? got.error : byStatus;
    const message = named ? String(got.message !== undefined ? got.message : got.error) : String(text || "").slice(0, 300) || `${status}`;
    return Object.assign(new Error(message), { kind, status });
  }
  async function request(path, body, opts) {
    const o = opts || {};
    const hasBody = body !== undefined && body !== null;
    const method = String(o.method || (hasBody ? "POST" : "GET")).toUpperCase();
    const init = { method, headers: { ...panelHeaders(), ...(o.headers || {}) }, cache: "no-store" };
    const bytes = hasBody && (body instanceof Blob || body instanceof ArrayBuffer || ArrayBuffer.isView(body));
    if (bytes) {                                                   // a picture, a file: sent as it is (a raw route's)
      init.body = body;
      if (!Object.keys(init.headers).some((k) => k.toLowerCase() === "content-type"))
        init.headers["Content-Type"] = (body instanceof Blob && body.type) || "application/octet-stream";
      if (o.keepalive && (body instanceof Blob ? body.size : body.byteLength) < 60000) init.keepalive = true;
    } else if (hasBody) {
      init.body = JSON.stringify(body);
      init.headers["Content-Type"] = "application/json";
      if (o.keepalive && init.body.length < 60000) init.keepalive = true;   // (the browser lets 64 KiB outlive a page)
    } else if (o.keepalive) init.keepalive = true;
    const r = await fetch(apiUrl(path, o.query), init);
    const text = await r.text();
    const json = /json/.test(r.headers.get("content-type") || "");
    let got = text;
    if (json) { try { got = text ? JSON.parse(text) : null; } catch { got = text; } }
    if (!r.ok) throw failed(r.status, json ? got : null, text);
    return r.status === 204 || text === "" ? null : got;
  }
  /** Frames: head length, data length (0xFFFFFFFF: none), both 4 bytes big-endian; the head's JSON; the data
   * (galaxia_app's frames.py). */
  const NO_DATA = 0xffffffff;
  function frames(path, query) {
    return makeStream((item, end) => {
      const ctl = new AbortController();
      (async () => {
        const r = await fetch(apiUrl(path, query), { headers: panelHeaders(), cache: "no-store", signal: ctl.signal });
        if (!r.ok) {
          const text = await r.text();
          let got = null;
          try { got = JSON.parse(text); } catch { /* not JSON */ }
          throw failed(r.status, got, text);
        }
        const reader = r.body.getReader();
        let buf = new Uint8Array(0);
        const decoder = new TextDecoder();
        for (;;) {
          const { value, done } = await reader.read();
          if (done) break;
          const more = new Uint8Array(buf.length + value.length);
          more.set(buf); more.set(value, buf.length);
          buf = more;
          let at = 0;
          while (buf.length - at >= 8) {
            const v = new DataView(buf.buffer, buf.byteOffset + at, 8);
            const hn = v.getUint32(0), dn = v.getUint32(4);
            const size = 8 + hn + (dn === NO_DATA ? 0 : dn);
            if (buf.length - at < size) break;
            const head = JSON.parse(decoder.decode(buf.subarray(at + 8, at + 8 + hn)));
            const data = dn === NO_DATA ? null : buf.slice(at + 8 + hn, at + size);
            item({ head, data });
            at += size;
          }
          buf = buf.slice(at);
        }
        if (buf.length) throw failure("invalid", `${path}: its frames were cut off`);
      })().then(() => end(null), (e) => end(e && e.name === "AbortError" ? null : e));
      return () => ctl.abort();
    });
  }
  /** Whether this dashboard serves `name` here: the panel's connection's calls (its hello), and the page's `ui`
   * calls (the page's hello) -- or, a page from before it said, each `ui` call but the desktop app's where it is not. */
  function has(name) {
    const n = String(name || "");
    if (n.startsWith("ui.")) {
      if (pageCalls) return pageCalls.includes(n) || (n === "ui.on_message" && !!socketCalls && socketCalls.includes(n));
      if (!(n in CALLS)) return false;
      if (n.startsWith("ui.native_")) return kit.native;
      if (n.startsWith("ui.spelling_")) return kit.spelling;
      return true;
    }
    return socketCalls ? socketCalls.includes(n) : false;
  }
  /** `text` in the context of the agent `channel`, or of each attached one: a context_stream from `source`. */
  async function tell(o, text, opts) {
    const p = opts || {};
    const stream = String(p.source || (info && info.label) || (info && info.app) || "app");
    const payload = { stream, author: String(p.author || stream), text: String(text) };
    if (typeof p.timestamp === "number") payload.timestamp = p.timestamp;   // (its own time: placed there)
    const event = { type: "context_stream", payload, ...(p.id ? { id: String(p.id) } : {}) };   // (an id: stored once)
    const channels = p.channel ? [String(p.channel)] : await o.agents.attached();
    for (const channel of channels) await o.events.insert([event], { channel });
  }
  /** fn(event) for each event of `types` as it is stored, those after `after` first: its place kept; subscribed again
   * as the panel's connection opens again (the dashboard restarted), or after its stream ends. */
  function follow(o, types, fn, opts) {
    if (typeof fn !== "function") throw new TypeError("galaxia.events.on: a function, please");
    const p = opts || {};
    let position = Number(p.after) || 0, closed = false, s = null;
    const again = () => { sockOpened.delete(again); start(); };
    function start() {
      if (closed) return;
      s = o.events.subscribe(types, { after: position, channel: p.channel || undefined }, (ev) => {
        if (closed || !ev) return;
        if (typeof ev.row_id === "number") { if (ev.row_id <= position) return; position = ev.row_id; }
        try { fn(ev); } catch (e) { setTimeout(() => { throw e; }); }
      });
      s.done.then((error) => {
        if (closed) return;
        if (error && error.kind && error.kind !== "gone") { console.error(error); return; }   // refused: it never will
        if (sock && sock.readyState === 1) setTimeout(start, 1000);
        else sockOpened.add(again);
      });
    }
    start();
    return { close() { closed = true; sockOpened.delete(again); if (s) s.close(); }, get position() { return position; } };
  }
  const galaxia = build(false);

  // -- what the page tells the panel

  function applyTheme(t) {
    const root = document.documentElement;
    root.style.colorScheme = t.mode;
    root.dataset.agTheme = t.mode;
    for (const [k, v] of Object.entries(t.vars || {})) root.style.setProperty(k, v);
  }

  window.addEventListener("message", (ev) => {
    if (ev.source !== window.parent || ev.origin !== HOST) return;
    const m = ev.data;
    if (!m || m.ag !== 1) return;
    if (m.re !== undefined) {
      const w = waiting.get(m.re);
      if (!w) return;
      waiting.delete(m.re);
      return m.ok ? w.resolve(m.value) : w.reject(new Error(m.error || "refused"));
    }
    switch (m.push) {
      case "item": { const s = opened.get(m.stream); if (s) s.item(m.value); break; }
      case "end": { const s = opened.get(m.stream); if (s) s.end(m.error || null); break; }
      case "theme": applyTheme(m.value); tellLocal("ui.theme", m.value); break;
      case "selection": tellLocal("ui.selection", m.value); break;
      case "attached": kit.attached = m.value || []; for (const fn of kit.on.attached) fn(kit.attached.slice()); break;
      case "actors":
        kit.actors = m.value || null;
        for (const fn of kit.on.actors) fn(kit.actors);
        if (kit.actorsAllowed && kit.actors) tellLocal("ui.actors", groupActors(kit.actors));
        break;
      case "still": tellLocal("ui.native_stills", m.value || {}); drawStill(m.value || {}); break;
    }
  });

  window.addEventListener("keydown", (ev) => {
    if (ev.defaultPrevented || !(ev.key === "Escape" || ev.metaKey || ev.ctrlKey)) return;
    if (ev.key === "Meta" || ev.key === "Control") return;
    post({ op: "_key", args: { key: ev.key, code: ev.code, meta: ev.metaKey, ctrl: ev.ctrlKey, shift: ev.shiftKey, alt: ev.altKey } });
  });

  // a press anywhere in the panel -- also one the panel's own code stops -- told to the page, which never hears it
  window.addEventListener("pointerdown", () => {
    if (HOST && window.parent !== window) post({ op: "_pressed", args: {} });
  }, true);

  let connecting = null;
  /** Connected: to the page around the panel (the instance it shows, the theme, the selection, its agents), then over
   * the panel's own connection -- whose id the page is told, to hand the panel what it asks of it. */
  function connect() {
    if (connecting) return connecting;
    if (!HOST || window.parent === window) return Promise.reject(new Error("not in the dashboard: an app's panel is opened there"));
    connecting = call("_hello", { protocol: PROTOCOL }).then(async (got) => {
      if (major(got.protocol) !== major(PROTOCOL)) {
        throw new Error(`the dashboard speaks protocol ${got.protocol}, this panel's kit ${PROTOCOL}: reload the dashboard`);
      }
      info = Object.freeze({ ...got.instance });
      kit.attached = got.attached || [];
      kit.states = got.states || {};
      kit.native = !!got.native;
      kit.spelling = !!got.spelling;
      pageCalls = Array.isArray(got.calls) ? got.calls.map(String) : null;
      kit.actors = got.actors || null;
      kit.actorsAllowed = !!got.actors;                            // (the page's hello has them for an app asking `actors`)
      now["ui.actors"] = groupActors(kit.actors);
      now["ui.selection"] = got.selection || null;
      if (got.theme) { now["ui.theme"] = got.theme; applyTheme(got.theme); }
      // its own connection: once it is open, ready; refused (an instance the dashboard doesn't know, a server without
      // WebSockets), the page's calls answered still, and the connection tried again till it opens
      await openSocket().then(onOpen_, (e) => {
        console.warn(`${info.label}: ${e.message}: tried again`);
        reopen(1000);
      });
      return galaxia;
    }).catch((e) => { connecting = null; throw e; });
    return connecting;
  }
  window.Galaxia = Object.freeze({ connect });

  // ---------------------------------------------------------------- the old kit (DEPRECATED): AgApp.connect()'s `ag`
  // Each of its calls is one of the definition's, given as the old one was, to the page (which answers them as it always
  // has); its handlers and its backend's messages the object's, over the panel's connection. Only what the definition
  // has not is the kit's own.

  // -- a native page over an element (ag.native): where it is, each frame, and whether something covers it
  const GRID = 5;                      // points across and down the element looked at for something over it
  let shown = null, reported = "";
  function covered(el, r) {
    for (let i = 0; i < GRID; i++)
      for (let j = 0; j < GRID; j++) {
        const hit = document.elementFromPoint(r.left + (r.width * (i + 0.5)) / GRID, r.top + (r.height * (j + 0.5)) / GRID);
        if (hit && hit !== el && !(hit.localName === "img" && hit.parentElement === el)) return true;
      }
    return false;
  }
  function report() {
    if (!kit.native) return;
    let place = null;
    if (shown && shown.el.isConnected) {
      const r = shown.el.getBoundingClientRect();
      if (r.width >= 2 && r.height >= 2 && shown.el.checkVisibility())
        place = { target: shown.target, x: r.left, y: r.top, w: r.width, h: r.height, covered: covered(shown.el, r) };
    }
    const said = JSON.stringify(place);
    if (said === reported) return;
    reported = said;
    galaxia.ui.nativePlace(place).catch(() => { reported = ""; });
  }
  const frame = () => new Promise((resolve) => requestAnimationFrame(() => resolve()));
  let stillAsked = 0;
  // the page's still picture (or none), in the element's own <img>; the page told once it is drawn, so the native
  // page is hidden only with its picture in its place
  async function drawStill(still) {
    const n = ++stillAsked;
    const el = shown && shown.target === still.target ? shown.el : null;
    const img = el && el.querySelector(":scope > img");
    if (!img) return;
    if (!still.url) { img.hidden = true; return; }
    img.src = still.url;
    Object.assign(img.style, { width: `${el.clientWidth}px`, height: `${el.clientHeight}px` });
    await img.decode().catch(() => {});
    if (n !== stillAsked) return;
    img.hidden = false;
    await frame();                     // (drawn in this frame, on screen by the next)
    await frame();
    if (n === stillAsked) call("_drawn", { target: still.target }).catch(() => {});
  }
  // the look, each frame and every 250 ms (frames stop while the window is hidden or covered) -- only while a native
  // page is shown: a panel without one is not woken each frame for nothing
  let loop = null;
  function look() {
    if (loop || !kit.native || !shown) return;
    const me = (loop = { interval: setInterval(() => step(me), 250) });
    const tick = () => { if (step(me)) requestAnimationFrame(tick); };
    requestAnimationFrame(tick);
  }
  function step(me) {                  // true while `me` is the loop and a native page is shown
    if (loop !== me) return false;
    if (!kit.native || !shown) { clearInterval(me.interval); loop = null; return false; }
    report();
    return true;
  }

  /** `on(cb)` of the old kit: each change after now (the stream's first item, what is now, left out). */
  const changes = (stream) => (cb) => { let first = true; stream((v) => { if (first) { first = false; return; } cb(v); }); };
  const g = build(true);                 // (its calls to the page)
  let ag = null;
  function oldKit() {
    const stateFns = new Set();
    g.agents.states((it) => {                                       // the attached agents' states, kept as they change
      if (!it || !it.channel) return;
      const next = { ...kit.states };
      if (it.state) next[it.channel] = it.state;
      else delete next[it.channel];
      kit.states = next;
      for (const fn of stateFns) fn(kit.states);
    });
    return {
      get app() { return info.app; },
      get label() { return info.label; },
      get gatherer() { return info.group; },
      get instance() { return info.id; },
      get title() { return info.title; },
      get folder() { return info.folder; },
      events: {
        read: (q) => { const o = q || {}; return g.events.read(o.types || [], { after: o.after, channel: o.channel, limit: o.limit }); },
        subscribe(types, onRow, opts) {
          const s = g.events.subscribe(types || [], { after: (opts && opts.after) || 0 }, onRow);
          s.done.then((e) => { if (e) console.error(e); });
          return () => s.close();
        },
        insert: (events, opts) => g.events.insert(events, { channel: (opts && opts.channel) || undefined }),
      },
      context: (stream, author, text) => ({ type: "context_stream", payload: { stream, author, text } }),
      tools: { handle: (name, fn) => g.tools.handle(name, fn), call: (name, args) => g.tools.call(name, args || {}) },
      native: {
        get available() { return kit.native; },
        show(el, target) { shown = target ? { el, target: String(target) } : null; report(); look(); },
        hide() { shown = null; report(); },
        release: () => g.ui.nativeRelease(),
      },
      spelling: {
        get available() { return kit.spelling; },
        check: (word) => (kit.spelling ? g.ui.spellingCheck(String(word || "")) : Promise.resolve(null)),
        learn: (word) => g.ui.spellingLearn(String(word || "")),
      },
      agents: {
        get attached() { return kit.attached.slice(); },
        onChange(cb) { kit.on.attached.add(cb); },
        attach: (channel) => g.agents.attach(channel),
        detach: (channel) => g.agents.detach(channel),
        state: (channel) => kit.states[channel] || null,
        onState(cb) { stateFns.add(cb); },
        send: (channel, text) => g.agents.send(channel, text),
        answer: (channel, c, choice) => g.agents.answer(channel, c, choice),
        interrupt: (channel) => g.agents.interrupt(channel),
        transcript: (channel, opts) => g.agents.transcript(channel, { after: (opts && opts.after) || 0 }),
        focus: (channel) => g.ui.focus(channel),
      },
      intents: {
        open: (kind, data) => g.ui.intent(kind, { data: data || {} }),
        on: (kind, cb) => g.intents.on(kind, cb),
      },
      selection: { get current() { return now["ui.selection"]; }, on: changes(g.ui.selection) },
      actors: {
        get current() { return kit.actors; },
        on(cb) { kit.on.actors.add(cb); },
        send: (channel, text) => g.agents.send(channel, text),
        answer: (channel, c, choice) => g.agents.answer(channel, c, choice),
        start: (o) => g.agents.start((o && o.text) || "", { harness: (o && o.harness) || undefined, folder: (o && o.folder) || undefined, attach: false })
          .then((channel) => ({ channel })),
        show: (channel) => g.ui.show(channel),
      },
      theme: { get current() { return now["ui.theme"]; }, on: changes(g.ui.theme) },
      notices: {
        send(n) {
          const o = n || {};
          return g.notices.send(o.title, { text: o.text, key: o.key, show: o.show, where: o.where });
        },
        clear: (which) => g.notices.clear(String(which || "")),
        onOpen: (cb) => g.notices.onOpen(cb),
      },
      links: {
        onOpen: (cb) => register("link", "", (args) => cb(args || {}), true),   // {href, path, part, values, form}
        href(path, part) {
          const segs = String(path || "").split("/").map(encodeURIComponent).join("/");
          return `ag://${info.app}/${segs}` + (part ? `#${encodeURIComponent(String(part))}` : "");
        },
        open: (href) => g.ui.link(String(href || "")),
      },
      onMessage: (cb) => { galaxia.ui.onMessage(cb); },
      api(path, init) {
        const q = new URLSearchParams({ gatherer: info.group, instance: info.id });
        return fetch(`/api/${String(path).replace(/^\/+/, "")}${String(path).includes("?") ? "&" : "?"}${q}`, init);
      },
      close: () => g.ui.close(),
    };
  }

  window.AgApp = Object.freeze({
    /** DEPRECATED: `Galaxia.connect()`. The old kit's `ag`, over the same object. */
    async connect() {
      await connect();
      if (!ag) { ag = oldKit(); look(); }        // (a page shown before the host said native pages are there)
      return ag;
    },
  });
})();
