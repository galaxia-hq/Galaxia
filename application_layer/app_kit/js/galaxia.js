/* The panel kit: what an app's panel runs to talk to the dashboard that frames it (application_layer/app_kit/DESIGN.md,
"Panels"). Served to every panel on its own origin at /_ag/galaxia.js (and at /_ag/app.js, its old name).

The panel is a page on the app's own origin -- http://127.0.0.1:<its port>, a port of the app's own, kept for it in the
home (application_layer/dashboard/app_ports.py) -- in an iframe of the dashboard's page. It loads this file and connects:

    <script src="/_ag/galaxia.js"></script>
    const galaxia = await Galaxia.connect();      // bound to the instance the panel shows: galaxia.instance

THE OBJECT has the calls of the backend's `galaxia.at(instance)`, with the same names, as galaxia_app's definition gives
them once (application_layer/galaxia_app/galaxia_app/definition.py: those whose `where` is "both" or "panel"); its types
are galaxia.d.ts. Its list of calls below is generated from the definition (frontend/scripts/gen-kit.mjs).

  - Names: the definition's, camelCase where it has snake_case -- `ui.native_place` is `galaxia.ui.nativePlace`,
    `docs.clear_zone` is `galaxia.docs.clearZone`, `links.on_open` is `galaxia.links.onOpen`.
  - Arguments: a call's required parameters, in the definition's order; then its optional ones, by name, in one object:
    `galaxia.agents.send(channel, text)`, `galaxia.events.read(["notes.changed"], { after: 40 })`,
    `galaxia.agents.start("Look at this", { harness: "codex", attach: false })`.
  - Answers: a promise of what the call answers, rejected with why the page refused it (or after a wait: 30 s; 3 min
    for tools.call; 1 min for starting or messaging an agent and reading a transcript -- a page reloaded meanwhile never
    answers).
  - Streams: a call the definition answers with a stream (`events.subscribe`, `agents.states`, `docs.open`,
    `ui.selection`, `ui.theme`, `ui.on_message`) returns a stream: `for await (const item of stream)`, or
    `stream.on(fn)` -- a function as the call's last argument is the same -- and `stream.close()`; `stream.done`
    settles once it has ended. `ui.selection` and `ui.theme` give what is now first, then each change.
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
    galaxia.ui          the page in front of the user, the panel's alone: selection, theme, focus, show, onMessage (what
                        the backend's panels.tell sends), intent, link, nativePlace, nativeRelease, spellingCheck,
                        spellingLearn, close

A handler's call that comes before the panel has registered one for it is held, and given once it has (a link clicked
that opened the panel, say); a tool's call with no handler fails at once.

Everything goes through the page around the panel, by postMessage to the dashboard's origin only, which answers each
call as the dashboard's routes do (frontend/src/features/apps/calls.ts), checked against the app's manifest.

`AgApp.connect()` and its `ag` object (app.d.ts), the kit before this one, still work, over the same object: DEPRECATED,
for the panels written against them until each moves to `Galaxia`. What it has that the definition has not: `ag.actors`
(the dashboard's whole list, in its own shape), `ag.native.show(el, target)` (a native page kept over an element, which
it reports with ui.nativePlace), `ag.links.href`, `ag.context` and `ag.api` (fetch on the panel's own origin).

Esc, and keys with Ctrl or ⌘ the panel leaves unhandled, go on to the page, as they would outside the frame. A press in
the panel is told to the page too, which closes what floats over it (a menu, Settings), as a press outside the frame
would. The page draws a × over the panel's top right corner (its panel closed, the app left open): a bar along the
panel's top keeps var(--ag-corner) clear at its right end, which this file sets on :root. */
(function () {
  "use strict";
  // ---- generated from galaxia_app's definition by frontend/scripts/gen-kit.mjs (`pnpm gen:kit`): not edited by hand
  const PROTOCOL = "1.0";
  // each call a panel makes: [where, its parameters in order ("?": optional), answered by a stream]
  const CALLS = {
    "agents.attached": ["both", [], false],
    "agents.list": ["both", ["all?"], false],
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
    "events.subscribe": ["both", ["types","after?"], true],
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
    "ui.selection": ["panel", [], true],
    "ui.theme": ["panel", [], true],
    "ui.focus": ["panel", ["channel"], false],
    "ui.show": ["panel", ["channel"], false],
    "ui.on_message": ["panel", [], true],
    "ui.intent": ["panel", ["kind","data?"], false],
    "ui.link": ["panel", ["href"], false],
    "ui.native_place": ["panel", ["place"], false],
    "ui.native_release": ["panel", [], false],
    "ui.spelling_check": ["panel", ["word"], false],
    "ui.spelling_learn": ["panel", ["word"], false],
    "ui.close": ["panel", [], false],
  };
  // each handler a panel registers: [what registers it, the parameter it is registered for, its parameters,
  // whether it answers]
  const HANDLERS = {
    panel_tool: ["tools.handle", "tool", ["tool","args","caller"], true],
    notice_opened: ["notices.on_open", null, ["where","id"], false],
    intent: ["intents.on", "kind", ["kind","data"], false],
    link: ["links.on_open", null, ["form","values","part?"], false],
  };
  // ---- end of what is generated

  const params = new URLSearchParams(location.search);
  const HOST = params.get("host") || ""; // the dashboard's origin: the only one listened to, and posted to
  // what the page's × covers at the panel's top right (frontend/src/features/apps/apps.css's .app-x: 28px, 6px in, and a
  // 6px gap), the same × as an actor pane's
  document.documentElement.style.setProperty("--ag-corner", "40px");
  const camel = (s) => s.replace(/_([a-z])/g, (_, c) => c.toUpperCase());
  const major = (p) => String(p || "").split(".")[0];

  // How long a call waits for the page's answer, in ms, before it fails: a page reloaded or gone between the call and
  // its answer never answers it. Each is longer than the page's own longest wait for it: a tool the app's panel answers
  // waits 30 s for a panel to be open and 120 s for its answer (application_layer/dashboard/app_host.py's PAGE_WAIT,
  // TOOL_WAIT); starting an agent or sending it a message waits on its terminal.
  const WAITS = { "tools.call": 180000, "agents.start": 60000, "agents.send": 60000, "agents.answer": 60000,
                  "agents.transcript": 60000 };
  const WAIT = 30000;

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

  // -- streams: a call answered by items until either side ends it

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

  /** A stream the page answers: its items pushed as they come, until either side ends it. */
  const pageStream = (op, args) => makeStream((item, end) => {
    const { id, promise } = ask(op, args, true);
    opened.set(id, { item, end: (error) => { opened.delete(id); end(error ? new Error(error) : null); } });
    promise.catch((e) => { if (opened.delete(id)) end(e); });
    return () => { if (opened.delete(id)) post({ op: "_close", args: { stream: id } }); };
  });

  // what the page pushes on its own, kept: the theme, the agent in focus, the backend's messages
  const local = { "ui.theme": new Set(), "ui.selection": new Set(), "ui.on_message": new Set() };
  const now = { "ui.theme": null, "ui.selection": null };
  const localStream = (op) => makeStream((item) => {
    if (op in now) queueMicrotask(() => item(now[op]));           // what is now, first
    local[op].add(item);
    return () => local[op].delete(item);
  });
  const tellLocal = (op, v) => { if (op in now) now[op] = v; for (const fn of [...local[op]]) fn(v); };

  // -- handlers: what the page asks of the panel

  const registered = new Map(); // a handler's name -> Map(key -> [{fn, raw}]); key "" for a handler of no key
  const held = new Map();       // a handler's name -> its calls with none registered for them yet: [{args, call}]
  function handlerFns(name, key) {
    const byKey = registered.get(name);
    return (byKey && byKey.get(key || "")) || [];
  }
  function register(name, key, fn, raw) {
    if (typeof fn !== "function") throw new TypeError(`${HANDLERS[name][0]}: a function, please`);
    if (!registered.has(name)) registered.set(name, new Map());
    const byKey = registered.get(name);
    const k = key || "";
    if (HANDLERS[name][3]) byKey.set(k, [{ fn, raw }]);            // one answers: the last registered
    else byKey.set(k, [...(byKey.get(k) || []), { fn, raw }]);
    const waited = held.get(name) || [];
    held.set(name, waited.filter((h) => (HANDLERS[name][1] ? String(h.args[HANDLERS[name][1]]) : "") !== k));
    for (const h of waited) if ((HANDLERS[name][1] ? String(h.args[HANDLERS[name][1]]) : "") === k) handle(name, h.args, h.call);
  }
  /** What a handler is given: its parameters in the definition's order, less the one it was registered for. */
  function given(name, args) {
    const [, key, ps] = HANDLERS[name];
    return ps.map((p) => p.replace(/\?$/, "")).filter((p) => p !== key).map((p) => args[p]);
  }
  async function handle(name, args, callId) {
    const def = HANDLERS[name];
    if (!def) return;
    const key = def[1] ? String(args[def[1]]) : "";
    const fns = handlerFns(name, key);
    if (!def[3]) {                                                  // told, not asked: each registered one, or held
      if (!fns.length) { if (!held.has(name)) held.set(name, []); held.get(name).push({ args, call: callId }); return; }
      for (const { fn, raw } of fns) {
        try { await (raw ? fn(args) : fn(...given(name, args))); } catch (e) { setTimeout(() => { throw e; }); }
      }
      return;
    }
    let result;
    try {
      if (!fns.length) throw new Error(`${key}: this panel answers no such ${def[1] || name}`);
      const { fn, raw } = fns[0];
      const got = await (raw ? fn(args) : fn(...given(name, args)));
      result = name === "panel_tool" ? toolResult(got) : got;
    } catch (e) {
      const said = String((e && e.message) || e);
      result = name === "panel_tool" ? { content: [{ type: "text", text: said }], isError: true } : { error: said };
    }
    if (callId !== undefined) call("_answer", { call: callId, handler: name, result }).catch(() => { /* asked of another panel too: its answer won */ });
  }
  const toolResult = (got) => typeof got === "string" ? { content: [{ type: "text", text: got }] }
    : got && Array.isArray(got.content) ? got : { content: [{ type: "text", text: JSON.stringify(got) }] };

  // -- the object

  let info = null;
  const kit = { attached: [], states: {}, actors: null, native: false, spelling: false,
                on: { attached: new Set(), actors: new Set() } };

  function bound(name, def) {
    const [, ps, stream] = def;
    const required = ps.filter((p) => !p.endsWith("?"));
    const optional = ps.filter((p) => p.endsWith("?")).map((p) => p.slice(0, -1));
    const js = `galaxia.${name.split(".")[0]}.${camel(name.split(".")[1])}`;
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
      if (!stream) return call(name, args);
      const s = name in local ? localStream(name) : pageStream(name, args);
      return each ? s.on(each) : s;
    };
  }

  const galaxia = { get protocol() { return PROTOCOL; }, get instance() { return info; } };
  for (const [name, def] of Object.entries(CALLS)) {
    const [part, what] = name.split(".");
    if (!galaxia[part]) galaxia[part] = {};
    galaxia[part][camel(what)] = bound(name, def);
  }
  for (const [name, [as, key]] of Object.entries(HANDLERS)) {
    const [part, what] = as.split(".");
    if (!galaxia[part]) galaxia[part] = {};
    galaxia[part][camel(what)] = key ? (k, fn) => register(name, String(k), fn, false) : (fn) => register(name, "", fn, false);
  }
  for (const part of Object.keys(galaxia)) if (typeof galaxia[part] === "object" && galaxia[part]) Object.freeze(galaxia[part]);
  Object.freeze(galaxia);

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
      case "message": tellLocal("ui.on_message", m.value); break;
      case "handle": handle(String(m.handler), m.args || {}, m.call); break;
      case "attached": kit.attached = m.value || []; for (const fn of kit.on.attached) fn(kit.attached.slice()); break;
      case "actors": kit.actors = m.value || null; for (const fn of kit.on.actors) fn(kit.actors); break;
      case "still": drawStill(m.value || {}); break;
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
  /** Connected to the page around the panel: the instance it shows, the theme, the selection, its agents. */
  function connect() {
    if (connecting) return connecting;
    if (!HOST || window.parent === window) return Promise.reject(new Error("not in the dashboard: an app's panel is opened there"));
    connecting = call("_hello", { protocol: PROTOCOL }).then((got) => {
      if (major(got.protocol) !== major(PROTOCOL)) {
        throw new Error(`the dashboard speaks protocol ${got.protocol}, this panel's kit ${PROTOCOL}: reload the dashboard`);
      }
      info = Object.freeze({ ...got.instance });
      kit.attached = got.attached || [];
      kit.states = got.states || {};
      kit.native = !!got.native;
      kit.spelling = !!got.spelling;
      kit.actors = got.actors || null;
      now["ui.selection"] = got.selection || null;
      if (got.theme) { now["ui.theme"] = got.theme; applyTheme(got.theme); }
      return galaxia;
    }, (e) => { connecting = null; throw e; });
    return connecting;
  }
  window.Galaxia = Object.freeze({ connect });

  // ---------------------------------------------------------------- the old kit (DEPRECATED): AgApp.connect()'s `ag`
  // Each of its calls is the object's, given as the old one was; only what the object has not is the kit's own.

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
  const g = galaxia;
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
      onMessage: (cb) => { g.ui.onMessage(cb); },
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
