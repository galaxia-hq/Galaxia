/* The panel kit: what an app's panel runs to talk to Galaxia (application_layer/app_kit/DESIGN.md, "Panels"). Served to
every panel on its own origin at /_galaxia/galaxia.js, its types at /_galaxia/galaxia.d.ts.

The panel is a page on the app's own origin -- http://127.0.0.1:<its port>, a port of the app's own, kept for it in the
home (application_layer/dashboard/app_ports.py) -- in an iframe of the dashboard's page. It loads this file and connects:

    <script src="/_galaxia/galaxia.js"></script>
    const galaxia = await Galaxia.connect();      // bound to the instance the panel shows: galaxia.instance

THE OBJECT has the calls of the backend's `galaxia.at(instance)`, with the same names, as galaxia_app's definition gives
them once (application_layer/galaxia_app/galaxia_app/definition.py: those whose `where` is "both" or "panel"); its types
are galaxia.d.ts. Its list of calls below is generated from the definition (frontend/compositor/scripts/gen-kit.mjs).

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
                        state, view, put, save, settle, clearZone, changes, writers -- and branches, approve, decide,
                        kept until the next major though agent branches were removed: [], and refused
    galaxia.intents     on(kind, fn): fn(data), the page asks the panel for something (open-file, open-url, ...)
    galaxia.links       onOpen(fn): fn(form, values, part), a link to something in this app (`ag://<app>/<path>#<part>`,
                        of a form its manifest's [[links]] lists) clicked: the panel shown first, then told
    galaxia.ui          the page in front of the user, the panel's alone: selection, theme, actors (the group's, as
                        the dashboard's list shows them: capability actors), focus, show, onMessage (what the backend's
                        panels.tell sends), intent, link, nativePlace, nativeRelease, nativeStills, nativeDrawn (a
                        native page over the panel, in the desktop app: where it goes, its still picture while something
                        covers it), spellingCheck, spellingLearn, close, requestFocus (the keyboard: the page focuses
                        the panel's frame, which a frame's own script can't do in every browser) -- and (1.3) mode,
                        compactHeight, setMode (the panel minimized, as an actor's pane is: "Minimized" below) and
                        popup (the kit's own: "Popups" below)

A handler's call that comes before the panel has registered one for it is held, and given once it has (a link clicked
that opened the panel, say); a tool's call with no handler fails at once.

MINIMIZED (1.3). The page minimizes a panel by the rules it minimizes an actor's pane by (its button, the bar above or
below it dragged past its least, panels side by side together, never with nothing whole left above or below), and
tells it its mode: `galaxia.ui.mode(fn)`, "whole" or "compact", what is now first. A panel whose manifest says
`[panel] compact = true` draws a small form of its own then, as tall as it asks (`galaxia.ui.compactHeight(px)`, as
its content changes: the page clamps it); any other is kept as it is, out of sight, the page's own one-line bar in its
place, and whole again at once. `galaxia.ui.setMode("whole" | "compact")` asks for either, as its button would.

POPUPS (1.3). `galaxia.ui.popup(name, {anchor, place, width, height, close})` opens one of its manifest's `[panel]
popups`: its own page again -- the same entry, on its own origin -- in a second frame the page places outside the
panel, above or below `anchor` (a rect in the panel's own coordinates) where there is room, and closes on Esc, a press
away from it and its anchor, or (close "hover") once the pointer has left both a moment. It resolves to a handle:
post(message) and onMessage(fn), over a MessagePort the page hands both frames (it relays nothing); onPlace(fn),
onClose(fn(why)), close(), closed, done. The page keeps a frame of the app's popup page loaded and waiting, so one
opens at once: in it, `Galaxia.connect()` resolves once it is opened, with `galaxia.popup` -- its name, and post,
onMessage and close, the panel that opened it at the other end -- its `galaxia.instance` its opener's, its height as
tall as its page within the range asked (its body measured). A popup has the page's `ui` calls that act on the page
(focus, show, intent, link, the theme) and its backend's requests (`galaxia.request`, `stream`, `url`); it has no
connection of its own, so it is never one of the instance's panels: what else it needs, it asks its opener.

THE KIT'S OWN, over the definition's calls (1.2):

    galaxia.request(path, body?, {method, query, keepalive})   its backend's /api/<path> for this instance, its JSON
                        answer (body: sent as JSON, POST unless `method` says -- a Blob, an ArrayBuffer or a typed
                        array sent as it is, its type the Blob's: a raw route's); a non-2xx answer rejects with an
                        Error whose `kind` and `message` are the backend's ({"error": kind, "message"}), and `status`
    galaxia.stream(path, query?)    its backend's Response.stream: a stream of {head, data} (data a Uint8Array, or null),
                        over an HTTP connection of its own (never the panel's calls'); `for await`, .on(fn), .close()
    galaxia.url(path, query?)       the URL of its backend's /api/<path> for this instance, as galaxia.request asks it:
                        for what the page loads by itself -- an <img src>, a link to download, a video -- which no
                        request of the kit's can make (it names no panel: Request.panel is None)
    galaxia.has(name)   whether this dashboard serves the call here: the panel's connection's (its hello), and the
                        page's `ui` calls (the page's hello: the desktop app's native views and spelling where it is);
                        `name` as the object has it, "ui.nativePlace", or as the definition does, "ui.native_place"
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
origin only (frontend/compositor/src/features/apps/host.ts).

Esc, and keys with Ctrl or ⌘ the panel leaves unhandled, go on to the page, as they would outside the frame. A press in
the panel is told to the page too, which closes what floats over it (a menu, Settings), as a press outside the frame
would. The page draws a × over the panel's top right corner (its panel closed, the app left open): a bar along the
panel's top keeps var(--ag-corner) clear at its right end, which this file sets on :root. */
(function () {
  "use strict";
  // ---- generated from galaxia_app's definition by frontend/compositor/scripts/gen-kit.mjs (`pnpm gen:kit`): not edited by hand
  const PROTOCOL = "1.3";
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
    "ui.mode": ["panel", [], true],
    "ui.compact_height": ["panel", ["px"], false],
    "ui.set_mode": ["panel", ["mode"], false],
    "ui.popup": ["panel", ["name","anchor?","place?","width?","height?","close?"], true],
    "instances.close": ["both", [], false],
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
  // the system tier's calls (galaxia.system.<part>), Galaxia's own apps' alone: as CALLS
  const SYSTEM = {
    "agents.send": ["both", ["channel","text","cid?","cols?","rows?","fullscreen?","group?"], false],
    "agents.answer": ["both", ["channel","call","choice"], false],
    "agents.interrupt": ["both", ["channel"], false],
    "agents.state": ["both", ["channel"], false],
    "agents.transcript": ["both", ["channel","after?","before?","group?"], false],
    "agents.view": ["both", ["channel","group?","detail?"], true],
    "agents.detail": ["both", ["channel","group?"], false],
    "agents.upload": ["both", ["data","type?","name?"], false],
    "agents.terminal": ["both", ["channel","cols","rows","open?","fullscreen?","group?"], true],
    "agents.type": ["both", ["channel","data"], false],
    "agents.resize": ["both", ["channel","cols","rows"], false],
    "agents.files": ["both", ["channel","group?","turn?","cwd?"], false],
    "agents.file_changes": ["both", ["channel","path","since","group?","cwd?"], false],
    "agents.image": ["both", ["row","call","group?"], false],
    "agents.history": ["both", ["channel","first","last?","group?"], false],
    "agents.context": ["both", ["read","group?"], false],
    "agents.rename": ["both", ["channel","name","group?","harness?","cwd?"], false],
    "agents.close": ["both", ["channel"], false],
    "agents.reopen": ["both", ["channel","cols?","rows?","fullscreen?","group?"], false],
    "agents.discard": ["both", ["channel"], false],
    "history.outline": ["both", ["group?","channel?","after?"], false],
    "history.event": ["both", ["row","group?"], false],
    "history.search": ["both", ["q","group?","channel?"], false],
    "history.build": ["both", ["channel","group?"], false],
    "history.export": ["both", ["rows","format?","group?"], false],
    "history.complete": ["both", ["rows","instruction","request?","purpose?","group?"], false],
    "history.job": ["both", ["job","wait?"], false],
    "history.stop": ["both", ["job"], false],
    "history.save": ["both", ["kind","made","target","directory?","harness?","version?"], false],
  };
  // ---- end of what is generated

  const params = new URLSearchParams(location.search);
  const HOST = params.get("host") || ""; // the dashboard's origin: the only one listened to, and posted to
  // a popup's frame (1.3: ui.popup), kept ready by the page: bound to its opener's instance once it is opened
  const POPUP = params.get("popup") === "1";
  const BOUND = { gatherer: params.get("gatherer") || "", instance: params.get("instance") || "" };
  // what the page's buttons cover at the panel's top right (frontend/compositor/src/features/apps/apps.css's .app-x: 28px, 6px in,
  // and a 6px gap), the same × as an actor pane's -- with its minimize button before it, where the panel can be
  // minimized, as the page says (its "corner")
  document.documentElement.style.setProperty("--ag-corner", POPUP ? "0px" : "40px");
  const camel = (s) => s.replace(/_([a-z])/g, (_, c) => c.toUpperCase());
  const major = (p) => String(p || "").split(".")[0];
  const failure = (kind, message) => Object.assign(new Error(message || kind), { kind: kind || "error" });

  // How long a call of the page's waits for its answer, in ms, before it fails: a page reloaded or gone between the call
  // and its answer never answers it. (A call over the panel's connection fails as the connection closes.)
  const WAIT = 30000;

  // ---------------------------------------------------------------- the page: postMessage

  let seq = 0;
  const waiting = new Map(); // a call's id -> {resolve, reject}
  const post = (m) => window.parent.postMessage({ ag: 1, ...m }, HOST);

  /** A call of the page's (`op`: a `ui` call's name, or the kit's own, "_..."): its answer. */
  function call(op, args) {
    const id = ++seq;
    const promise = new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        if (waiting.delete(id)) reject(new Error(`${op}: the dashboard did not answer in ${WAIT / 1000} s`));
      }, WAIT);
      const settle = (fn) => (v) => { clearTimeout(timer); fn(v); };
      waiting.set(id, { resolve: settle(resolve), reject: settle(reject) });
    });
    post({ id, op, args: args || {} });
    return promise;
  }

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

  // what comes on its own, kept: the theme, the agent in focus and the group's actors (the page's), the backend's
  // messages (over the panel's connection, one stream for all, opened again with it), a native page's still pictures
  // (the page's, from the desktop app), the panel's mode (the page's, 1.3)
  const local = { "ui.theme": new Set(), "ui.selection": new Set(), "ui.actors": new Set(), "ui.on_message": new Set(),
                  "ui.native_stills": new Set(), "ui.mode": new Set() };
  const now = { "ui.theme": null, "ui.selection": null, "ui.actors": null, "ui.mode": "whole" };
  const localStream = (op) => makeStream((item, end) => {
    if (op === "ui.actors" && !kit.actorsAllowed) {                 // (the page tells only an app asking `actors`)
      queueMicrotask(() => end(failure("refused", `${info ? info.label : "this app"} may not see the group's actors`)));
      return null;
    }
    if (op in now) queueMicrotask(() => item(now[op]));            // what is now, first
    local[op].add(item);
    return () => local[op].delete(item);
  });
  /** The group's actors, from the dashboard's whole list as the page pushes it: ui.actors' items -- {agents, harnesses,
   * start_cwd, home_dir, cwd}. */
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
      if (POPUP) return reject(failure("refused", `${name}: a popup has no connection of its own -- ask the panel that opened it`));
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
  const kit = { actors: null, actorsAllowed: false, native: false, spelling: false };

  /** A call of the definition's as the object's member: over the panel's connection where it is "both" (and
   * ui.on_message); to the page where it is the page's (the rest of `ui`; a stream of those, the kit's own). */
  function bound(name, def, on = "galaxia") {
    const [where, ps, stream] = def;
    const required = ps.filter((p) => !p.endsWith("?"));
    const optional = ps.filter((p) => p.endsWith("?")).map((p) => p.slice(0, -1));
    const js = `${on}.${name.split(".")[0]}.${camel(name.split(".")[1])}`;
    const socket = where === "both";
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
      const s = name in local ? localStream(name) : sockStream(name, args);
      return each ? s.on(each) : s;
    };
  }

  /** The object: each call bound as `bound` binds it; its handlers' registrations; and the kit's own. */
  function build() {
    const o = { get protocol() { return PROTOCOL; }, get instance() { return info; }, request, stream: frames, has,
                url: apiUrl, get popup() { return popupSelf; } };
    for (const [name, def] of Object.entries(CALLS)) {
      const [part, what] = name.split(".");
      if (!o[part]) o[part] = {};
      o[part][camel(what)] = bound(name, def);
    }
    for (const [name, [as, key]] of Object.entries(HANDLERS)) {
      const [part, what] = as.split(".");
      if (!o[part]) o[part] = {};
      o[part][camel(what)] = key ? (k, fn) => register(name, String(k), fn, false) : (fn) => register(name, "", fn, false);
    }
    // the system tier's: Galaxia's own apps' alone (galaxia-system.d.ts), refused to any other -- `galaxia.system.<part>`
    o.system = {};
    for (const [name, def] of Object.entries(SYSTEM)) {
      const [part, what] = name.split(".");
      if (!o.system[part]) o.system[part] = {};
      o.system[part][camel(what)] = bound(name, def, "galaxia.system");
    }
    for (const part of Object.keys(o.system)) Object.freeze(o.system[part]);
    Object.freeze(o.system);
    o.agents.tell = (text, opts) => tell(o, text, opts);
    o.events.on = (types, fn, opts) => follow(o, types, fn, opts);
    o.ui.popup = (name, opts) => openPopup(name, opts);
    for (const part of Object.keys(o)) if (typeof o[part] === "object" && o[part]) Object.freeze(o[part]);
    return Object.freeze(o);
  }

  // ---------------------------------------------------------------- the kit's own: requests, frames, url, has, tell, on

  /** Its backend's /api/<path>, for this panel's instance: its query, then the instance (`gatherer`, `instance`: the
   * dashboard's own keys) -- galaxia.url, and what galaxia.request and galaxia.stream ask (with the panel's connection
   * named in a header, X-Galaxia-Panel: its id, as panels.on_open gave it). */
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
  /** Whether this dashboard serves `name` here -- named as the object has it (camelCase, "ui.nativePlace") or as the
   * definition does ("ui.native_place") -- the panel's connection's calls (its hello), and the page's `ui` calls (the
   * page's hello) -- or, a page from before it said, each `ui` call but the desktop app's where it is not. A system
   * call, "system.<part>.<what>": its connection's hello lists it, to an app of Galaxia's own alone. */
  function has(name) {
    const n = String(name || "").replace(/[A-Z]/g, (c) => `_${c.toLowerCase()}`);   // the definition's name
    if (n.startsWith("system.")) return !!socketCalls && n.slice(7) in SYSTEM && socketCalls.includes(n.slice(7));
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
  // ---------------------------------------------------------------- popups (1.3)

  /** A port's messages to `fns`, each registered; those that came before the first was, held for it. */
  function portEnd(port) {
    const fns = new Set(), early = [];
    port.onmessage = (ev) => {
      if (!fns.size) return early.push(ev.data);
      for (const fn of [...fns]) { try { fn(ev.data); } catch (e) { setTimeout(() => { throw e; }); } }
    };
    return {
      post(m) { port.postMessage(m); },
      on(fn) {
        if (typeof fn !== "function") throw new TypeError("a function, please");
        fns.add(fn);
        for (const m of early.splice(0)) { try { fn(m); } catch (e) { setTimeout(() => { throw e; }); } }
      },
    };
  }

  // THE PANEL'S SIDE: each popup it has open, by the page's id for it -- its anchor (for the pointer on it, a hover
  // popup's), and what its handle is told
  const popups = new Map();
  const pointer = { x: -1, y: -1, in: false };
  const inRect = (r, x, y) => !!r && x >= r.x && y >= r.y && x < r.x + r.w && y < r.y + r.h;
  /** galaxia.ui.popup: the page asked, its answer a handle (GalaxiaPopup) on the port it hands this panel. */
  async function openPopup(name, opts) {
    const o = opts || {};
    if (typeof name !== "string" || !name) throw new TypeError("galaxia.ui.popup: its name, one of the manifest's [panel] popups");
    if (o.close !== undefined && o.close !== "hover" && o.close !== "press")
      throw new TypeError('galaxia.ui.popup: close "press" (the default) or "hover"');
    const anchor = o.anchor ? { x: +o.anchor.x || 0, y: +o.anchor.y || 0, w: +o.anchor.w || 0, h: +o.anchor.h || 0 } : null;
    const args = { name, ...(anchor ? { anchor } : {}) };
    for (const k of ["place", "width", "height", "close"]) if (o[k] !== undefined) args[k] = o[k];
    const got = await call("ui.popup", args);
    const id = String(got.id);
    const end = portEnd(got.port);
    const placed = new Set(), closedFns = new Set();
    let side = got.side || "below", closed = false, settle;
    const done = new Promise((resolve) => { settle = resolve; });
    const handle = {
      get name() { return name; },
      get side() { return side; },
      get closed() { return closed; },
      get done() { return done; },
      post(m) { if (!closed) end.post(m); },
      onMessage(fn) { end.on(fn); return handle; },
      onPlace(fn) { if (typeof fn === "function") placed.add(fn); return handle; },
      onClose(fn) { if (typeof fn === "function") closedFns.add(fn); return handle; },
      close() { if (!closed) call("_popup_close", { id }).catch(() => {}); },
    };
    const mine = {
      anchor: anchor, hover: o.close === "hover", on: null,
      place(v) { side = v.side || side; for (const fn of [...placed]) { try { fn(v); } catch (e) { setTimeout(() => { throw e; }); } } },
      closed(why) {
        if (closed) return;
        closed = true;
        popups.delete(id);
        try { got.port.close(); } catch { /* gone */ }
        settle(why);
        for (const fn of [...closedFns]) { try { fn(why); } catch (e) { setTimeout(() => { throw e; }); } }
      },
    };
    popups.set(id, mine);
    hoverSay(id, mine);
    return handle;
  }
  /** What the page tells of a popup of this panel's: placed (again), or closed and why. */
  function popupEvent(v) {
    const p = popups.get(String(v.id));
    if (!p) return;
    if (v.event === "placed") p.place(v);
    else if (v.event === "closed") p.closed(String(v.why || "closed"));
  }
  /** A hover popup's: whether the pointer is on its anchor, told the page as it changes (the page knows when it is on
   * the popup, and closes it a moment after it is on neither). */
  function hoverSay(id, p) {
    if (!p.hover) return;
    const on = pointer.in && inRect(p.anchor || { x: 0, y: 0, w: innerWidth, h: innerHeight }, pointer.x, pointer.y);
    if (on === p.on) return;
    p.on = on;
    post({ op: "_popup_hover", args: { id, on } });
  }
  let onPopup = false;
  const pointerAt = (x, y, inside) => {
    pointer.x = x; pointer.y = y; pointer.in = inside;
    for (const [id, p] of popups) hoverSay(id, p);
    // a popup's own page: whether the pointer is on it, told the page as it changes (a hover popup stays while it is)
    if (POPUP && popupSelf && inside !== onPopup) {
      onPopup = inside;
      post({ op: "_popup_hover", args: { on: inside } });
    }
  };
  window.addEventListener("pointermove", (ev) => pointerAt(ev.clientX, ev.clientY, true), true);
  window.addEventListener("mouseout", (ev) => { if (!ev.relatedTarget) pointerAt(-1, -1, false); });   // (out of the frame)

  // THE POPUP'S SIDE: opened by the page (its "opened" push, with the popup's end of the port), its height told as its
  // page's changes
  let popupSelf = null;
  let opened = null;
  const whenOpened = new Promise((resolve) => { opened = resolve; });
  function popupOpened(v, port) {
    if (popupSelf) return;
    const end = portEnd(port);
    popupSelf = Object.freeze({
      name: String(v.name || ""),
      post(m) { end.post(m); },
      onMessage(fn) { end.on(fn); return popupSelf; },
      close() { call("_popup_close", {}).catch(() => {}); },
    });
    opened(v);
  }
  /** Its page's height, as tall as its body is (its margins too): the page sizes the popup's frame to it -- told first
   * once its page has drawn what it opened with (a ResizeObserver's first look, at the next frame). */
  function popupSized() {
    let told = -1;
    const tell = () => {
      const b = document.body;
      if (!b) return;
      const cs = getComputedStyle(b);
      const h = Math.ceil(b.getBoundingClientRect().height + (parseFloat(cs.marginTop) || 0) + (parseFloat(cs.marginBottom) || 0));
      if (h === told) return;
      told = h;
      post({ op: "_popup_size", args: { h } });
    };
    if (typeof ResizeObserver === "undefined") return tell();
    if (document.body) new ResizeObserver(tell).observe(document.body);
  }

  const galaxia = build();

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
      if (!m.ok) return w.reject(new Error(m.error || "refused"));
      return w.resolve(ev.ports && ev.ports.length ? { ...m.value, port: ev.ports[0] } : m.value);   // (a popup's port)
    }
    switch (m.push) {
      case "theme": applyTheme(m.value); tellLocal("ui.theme", m.value); break;
      case "selection": tellLocal("ui.selection", m.value); break;
      case "actors":
        kit.actors = m.value || null;
        if (kit.actorsAllowed && kit.actors) tellLocal("ui.actors", groupActors(kit.actors));
        break;
      case "still": tellLocal("ui.native_stills", m.value || {}); break;
      case "mode": tellLocal("ui.mode", m.value); break;
      case "corner": document.documentElement.style.setProperty("--ag-corner", `${Number(m.value) || 0}px`); break;
      case "popup": popupEvent(m.value || {}); break;
      case "opened": if (POPUP && ev.ports && ev.ports.length) popupOpened(m.value || {}, ev.ports[0]); break;
    }
  });

  window.addEventListener("keydown", (ev) => {
    if (ev.defaultPrevented || !(ev.key === "Escape" || ev.metaKey || ev.ctrlKey)) return;
    if (ev.key === "Meta" || ev.key === "Control") return;
    post({ op: "_key", args: { key: ev.key, code: ev.code, meta: ev.metaKey, ctrl: ev.ctrlKey, shift: ev.shiftKey, alt: ev.altKey } });
  });

  // a press anywhere in the panel -- also one the panel's own code stops -- told to the page, which never hears it, with
  // where (a press on a popup's anchor leaves it open)
  window.addEventListener("pointerdown", (ev) => {
    pointerAt(ev.clientX, ev.clientY, true);
    if (HOST && window.parent !== window) post({ op: "_pressed", args: { x: ev.clientX, y: ev.clientY } });
  }, true);

  let connecting = null;
  /** Connected: to the page around the panel (the instance it shows, the theme, the selection, its agents), then over
   * the panel's own connection -- whose id the page is told, to hand the panel what it asks of it. */
  function connect() {
    if (connecting) return connecting;
    if (!HOST || window.parent === window) return Promise.reject(new Error("not in the dashboard: an app's panel is opened there"));
    if (POPUP) return (connecting = connectPopup());
    connecting = call("_hello", { protocol: PROTOCOL }).then(async (got) => {
      if (major(got.protocol) !== major(PROTOCOL)) {
        throw new Error(`the dashboard speaks protocol ${got.protocol}, this panel's kit ${PROTOCOL}: reload the dashboard`);
      }
      info = Object.freeze({ ...got.instance });
      kit.native = !!got.native;
      kit.spelling = !!got.spelling;
      pageCalls = Array.isArray(got.calls) ? got.calls.map(String) : null;
      if (got.mode) now["ui.mode"] = got.mode;
      if (got.corner !== undefined) document.documentElement.style.setProperty("--ag-corner", `${Number(got.corner) || 0}px`);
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
  /** A popup's frame connected: to the page (the theme, the calls it serves), then -- once the page opens it -- bound
   * to its opener's instance, `galaxia.popup` its own. No connection of its own (it is no panel of the instance). */
  function connectPopup() {
    return call("_hello", { protocol: PROTOCOL, popup: true }).then(async (got) => {
      if (major(got.protocol) !== major(PROTOCOL)) {
        throw new Error(`the dashboard speaks protocol ${got.protocol}, this panel's kit ${PROTOCOL}: reload the dashboard`);
      }
      kit.spelling = !!got.spelling;
      pageCalls = Array.isArray(got.calls) ? got.calls.map(String) : null;
      if (got.theme) { now["ui.theme"] = got.theme; applyTheme(got.theme); }
      const v = await whenOpened;
      info = Object.freeze({ ...(v.instance || {}) });
      BOUND.gatherer = info.group || "";
      BOUND.instance = info.id || "";
      now["ui.selection"] = v.selection || null;
      if (v.theme) { now["ui.theme"] = v.theme; applyTheme(v.theme); }
      queueMicrotask(popupSized);
      return galaxia;
    }).catch((e) => { connecting = null; throw e; });
  }
  window.Galaxia = Object.freeze({ connect });
})();
