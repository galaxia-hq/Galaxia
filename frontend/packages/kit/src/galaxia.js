/* The panel kit: what an app's panel runs to talk to Galaxia (application_layer/app_kit/DESIGN.md, "Panels"). Served to
every panel on its own origin at /_galaxia/galaxia.js, its types at /_galaxia/galaxia.d.ts. Built from this module and
the protocol's core it is built on (@galaxia/protocol: the definition's calls, messages and their ids, requests and
replies both ways, streams, bytes, frames, errors by kind) into one plain script (build.mjs).

The panel is a page on the app's own origin -- http://127.0.0.1:<its port>, a port of the app's own, kept for it in the
home (application_layer/dashboard/app_ports.py) -- in an iframe of the dashboard's page. It loads this file and connects:

    <script src="/_galaxia/galaxia.js"></script>
    const galaxia = await Galaxia.connect();      // bound to the instance the panel shows: galaxia.instance

THE OBJECT has the calls of the backend's `galaxia.at(instance)`, with the same names, as galaxia_app's definition gives
them once (application_layer/galaxia_app/galaxia_app/definition.py: those whose `where` is "both" or "panel"); its types
are galaxia.d.ts. Its list of calls is generated from the definition (scripts/gen-kit.mjs: the protocol's CALLS).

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
import {
  apiPath,
  bindArgs,
  CALLS,
  camel,
  compatible,
  definitionName,
  failed,
  failure,
  FrameReader,
  HANDLERS,
  makeStream,
  MARK,
  namesBytes,
  pack,
  Peer,
  PROTOCOL,
  raiseApart,
  SYSTEM,
  unpack,
} from "@galaxia/protocol";
import { handle, register } from "./handlers.js";
import { BOUND, call, HOST, page, post, POPUP } from "./page.js";
import { openPopup, pointerAt, popupEvent, popupOpened, popupSelf, popupSized, whenOpened } from "./popups.js";

// what comes on its own, kept: the theme, the agent in focus and the group's actors (the page's), the backend's
// messages (over the panel's connection, one stream for all, opened again with it), a native page's still pictures
// (the page's, from the desktop app), the panel's mode (the page's, 1.3)
const local = {
  "ui.theme": new Set(),
  "ui.selection": new Set(),
  "ui.actors": new Set(),
  "ui.on_message": new Set(),
  "ui.native_stills": new Set(),
  "ui.mode": new Set(),
};
const now = { "ui.theme": null, "ui.selection": null, "ui.actors": null, "ui.mode": "whole" };
const localStream = (op) =>
  makeStream((item, end) => {
    if (op === "ui.actors" && !kit.actorsAllowed) {
      // (the page tells only an app asking `actors`)
      queueMicrotask(() => end(failure("refused", `${info ? info.label : "this app"} may not see the group's actors`)));
      return null;
    }
    if (op in now) queueMicrotask(() => item(now[op])); // what is now, first
    local[op].add(item);
    return () => local[op].delete(item);
  });
/** The group's actors, from the dashboard's whole list as the page pushes it: ui.actors' items -- {agents, harnesses,
 * start_cwd, home_dir, cwd}. */
function groupActors(all) {
  if (!all) return null;
  const g = (all.gatherers || []).find((x) => x.name === (info && info.group)) || {};
  return {
    agents: g.agents || [],
    harnesses: all.harnesses || [],
    start_cwd: g.start_cwd || null,
    home_dir: all.home_dir || "",
    cwd: all.cwd || "",
  };
}
const tellLocal = (op, v) => {
  if (op in now) now[op] = v;
  for (const fn of [...local[op]]) fn(v);
};

// ---------------------------------------------------------------- the panel's own connection: a WebSocket

let sock = null;
let panelId = ""; // the panel's connection's id, as the dashboard names it (panels.on_open's `panel`)
let socketCalls = null; // the calls the connection serves, as its hello says
let pageCalls = null; // the `ui` calls the page serves, as its hello says
const sockOpened = new Set(); // each told once the connection opens (again): events.on's
/** A message over the connection: its JSON, and its bytes in the binary frame after it. */
function sockSend(message) {
  const [value, blob] = pack(message);
  sock.send(JSON.stringify(value));
  if (blob) sock.send(blob);
}
// the protocol's requests and replies over it, the panel's ids odd; a handler's call answered (`handle`)
const peer = new Peer({
  send: sockSend,
  open: () => !!sock && sock.readyState === 1,
  first: 1,
  what: "the panel's connection",
  serve: (name, args) => handle(name, args),
});
/** A popup has no connection of its own: what it would ask over one is its opener's to ask. */
const noneInPopup = (name) => () =>
  POPUP ? failure("refused", `${name}: a popup has no connection of its own -- ask the panel that opened it`) : null;
/** A call over the connection: its answer; or, `stream`, its items to `stream` once it is one. */
const sockAsk = (name, args, stream) => peer.ask(name, args, stream, noneInPopup(name));
const sockStream = (name, args) => peer.stream(name, args, noneInPopup(name));

/** The panel's connection opened, its hellos exchanged: its id, as the dashboard names it to the page. */
function openSocket() {
  return new Promise((resolve, reject) => {
    const q = new URLSearchParams(BOUND);
    const ws = new WebSocket(`${location.origin.replace(/^http/, "ws")}/_galaxia/ws?${q}`);
    ws.binaryType = "arraybuffer";
    let hello = false,
      held = null;
    ws.onopen = () => ws.send(JSON.stringify({ hello: { protocol: PROTOCOL, library: "galaxia-panel-kit" } }));
    ws.onmessage = (ev) => {
      let m;
      if (typeof ev.data !== "string") {
        // a message's bytes, after it
        if (!held) return;
        m = unpack(held, new Uint8Array(ev.data));
        held = null;
      } else {
        try {
          m = JSON.parse(ev.data);
        } catch {
          return;
        }
        if (m && m.bytes) {
          delete m.bytes;
          held = m;
          return;
        }
        if (namesBytes(ev.data)) m = unpack(m, new Uint8Array(0)); // its bytes all empty: no frame after it
      }
      if (!hello) {
        hello = true;
        const h = (m && m.hello) || {};
        if (h.refused || !compatible(h.protocol, PROTOCOL))
          return reject(
            new Error(h.refused || `the dashboard speaks protocol ${h.protocol}, this panel's kit ${PROTOCOL}`),
          );
        sock = ws;
        socketCalls = Array.isArray(h.calls) ? h.calls.map(String) : null;
        return resolve(String(h.conn || ""));
      }
      peer.take(m);
    };
    ws.onclose = () => {
      if (!hello) reject(new Error("the panel's connection to the dashboard was refused"));
      if (sock === ws) {
        sock = null;
        panelId = "";
        peer.gone("the panel's connection to the dashboard closed");
        reopen(1000);
      }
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

// ---------------------------------------------------------------- the object

let info = null;
const kit = { actors: null, actorsAllowed: false, native: false, spelling: false };

/** A call of the definition's as the object's member: over the panel's connection where it is "both" (and
 * ui.on_message); to the page where it is the page's (the rest of `ui`; a stream of those, the kit's own). */
function bound(name, def, on = "galaxia") {
  const js = `${on}.${name.split(".")[0]}.${camel(name.split(".")[1])}`;
  const socket = def.where === "both";
  return function (...got) {
    const each = def.stream && typeof got[got.length - 1] === "function" ? got.pop() : null;
    let args;
    try {
      args = bindArgs(js, def.params, got);
    } catch (e) {
      if (def.stream) throw e;
      return Promise.reject(e);
    }
    if (!def.stream) return socket ? sockAsk(name, args).promise : call(name, args);
    const s = name in local ? localStream(name) : sockStream(name, args);
    return each ? s.on(each) : s;
  };
}

/** The object: each call bound as `bound` binds it; its handlers' registrations; and the kit's own. */
function build() {
  const o = {
    get protocol() {
      return PROTOCOL;
    },
    get instance() {
      return info;
    },
    request,
    stream: frames,
    has,
    url: apiUrl,
    get popup() {
      return popupSelf;
    },
  };
  for (const [name, def] of Object.entries(CALLS)) {
    const [part, what] = name.split(".");
    if (!o[part]) o[part] = {};
    o[part][camel(what)] = bound(name, def);
  }
  for (const [name, { as, key }] of Object.entries(HANDLERS)) {
    const [part, what] = as.split(".");
    if (!o[part]) o[part] = {};
    o[part][camel(what)] = key
      ? (k, fn) => register(name, String(k), fn, false)
      : (fn) => register(name, "", fn, false);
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
const apiUrl = (path, query) =>
  apiPath(path, query, (info && info.group) || BOUND.gatherer, (info && info.id) || BOUND.instance);
const panelHeaders = () => (panelId ? { "X-Galaxia-Panel": panelId } : {});
async function request(path, body, opts) {
  const o = opts || {};
  const hasBody = body !== undefined && body !== null;
  const method = String(o.method || (hasBody ? "POST" : "GET")).toUpperCase();
  const init = { method, headers: { ...panelHeaders(), ...(o.headers || {}) }, cache: "no-store" };
  const bytes = hasBody && (body instanceof Blob || body instanceof ArrayBuffer || ArrayBuffer.isView(body));
  if (bytes) {
    // a picture, a file: sent as it is (a raw route's)
    init.body = body;
    if (!Object.keys(init.headers).some((k) => k.toLowerCase() === "content-type"))
      init.headers["Content-Type"] = (body instanceof Blob && body.type) || "application/octet-stream";
    if (o.keepalive && (body instanceof Blob ? body.size : body.byteLength) < 60000) init.keepalive = true;
  } else if (hasBody) {
    init.body = JSON.stringify(body);
    init.headers["Content-Type"] = "application/json";
    if (o.keepalive && init.body.length < 60000) init.keepalive = true; // (the browser lets 64 KiB outlive a page)
  } else if (o.keepalive) init.keepalive = true;
  const r = await fetch(apiUrl(path, o.query), init);
  const text = await r.text();
  const json = /json/.test(r.headers.get("content-type") || "");
  let got = text;
  if (json) {
    try {
      got = text ? JSON.parse(text) : null;
    } catch {
      got = text;
    }
  }
  if (!r.ok) throw failed(r.status, json ? got : null, text);
  return r.status === 204 || text === "" ? null : got;
}
/** Its backend's Response.stream: its frames as they come (the protocol's FrameReader), over a request of its own. */
function frames(path, query) {
  return makeStream((item, end) => {
    const ctl = new AbortController();
    (async () => {
      const r = await fetch(apiUrl(path, query), { headers: panelHeaders(), cache: "no-store", signal: ctl.signal });
      if (!r.ok) {
        const text = await r.text();
        let got = null;
        try {
          got = JSON.parse(text);
        } catch {
          /* not JSON */
        }
        throw failed(r.status, got, text);
      }
      const reader = r.body.getReader();
      const frames = new FrameReader();
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        for (const f of frames.push(value)) item(f);
      }
      if (!frames.whole) throw failure("invalid", `${path}: its frames were cut off`);
    })().then(
      () => end(null),
      (e) => end(e && e.name === "AbortError" ? null : e),
    );
    return () => ctl.abort();
  });
}
/** Whether this dashboard serves `name` here -- named as the object has it (camelCase, "ui.nativePlace") or as the
 * definition does ("ui.native_place") -- the panel's connection's calls (its hello), and the page's `ui` calls (the
 * page's hello) -- or, a page from before it said, each `ui` call but the desktop app's where it is not. A system
 * call, "system.<part>.<what>": its connection's hello lists it, to an app of Galaxia's own alone. */
function has(name) {
  const n = definitionName(name);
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
  if (typeof p.timestamp === "number") payload.timestamp = p.timestamp; // (its own time: placed there)
  const event = { type: "context_stream", payload, ...(p.id ? { id: String(p.id) } : {}) }; // (an id: stored once)
  const channels = p.channel ? [String(p.channel)] : await o.agents.attached();
  for (const channel of channels) await o.events.insert([event], { channel });
}
/** fn(event) for each event of `types` as it is stored, those after `after` first: its place kept; subscribed again
 * as the panel's connection opens again (the dashboard restarted), or after its stream ends. */
function follow(o, types, fn, opts) {
  if (typeof fn !== "function") throw new TypeError("galaxia.events.on: a function, please");
  const p = opts || {};
  let position = Number(p.after) || 0,
    closed = false,
    s = null;
  const again = () => {
    sockOpened.delete(again);
    start();
  };
  function start() {
    if (closed) return;
    s = o.events.subscribe(types, { after: position, channel: p.channel || undefined }, (ev) => {
      if (closed || !ev) return;
      if (typeof ev.row_id === "number") {
        if (ev.row_id <= position) return;
        position = ev.row_id;
      }
      try {
        fn(ev);
      } catch (e) {
        raiseApart(e);
      }
    });
    s.done.then((error) => {
      if (closed) return;
      if (error && error.kind && error.kind !== "gone") {
        console.error(error); // refused: it never will
        return;
      }
      if (sock && sock.readyState === 1) setTimeout(start, 1000);
      else sockOpened.add(again);
    });
  }
  start();
  return {
    close() {
      closed = true;
      sockOpened.delete(again);
      if (s) s.close();
    },
    get position() {
      return position;
    },
  };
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
  if (!m || m.ag !== MARK) return;
  if (m.re !== undefined) {
    page.answered(m, ev.ports && ev.ports.length ? ev.ports[0] : undefined); // (a popup's port)
    return;
  }
  switch (m.push) {
    case "theme":
      applyTheme(m.value);
      tellLocal("ui.theme", m.value);
      break;
    case "selection":
      tellLocal("ui.selection", m.value);
      break;
    case "actors":
      kit.actors = m.value || null;
      if (kit.actorsAllowed && kit.actors) tellLocal("ui.actors", groupActors(kit.actors));
      break;
    case "still":
      tellLocal("ui.native_stills", m.value || {});
      break;
    case "mode":
      tellLocal("ui.mode", m.value);
      break;
    case "corner":
      document.documentElement.style.setProperty("--ag-corner", `${Number(m.value) || 0}px`);
      break;
    case "popup":
      popupEvent(m.value || {});
      break;
    case "opened":
      if (POPUP && ev.ports && ev.ports.length) popupOpened(m.value || {}, ev.ports[0]);
      break;
  }
});

window.addEventListener("keydown", (ev) => {
  if (ev.defaultPrevented || !(ev.key === "Escape" || ev.metaKey || ev.ctrlKey)) return;
  if (ev.key === "Meta" || ev.key === "Control") return;
  post({
    op: "_key",
    args: { key: ev.key, code: ev.code, meta: ev.metaKey, ctrl: ev.ctrlKey, shift: ev.shiftKey, alt: ev.altKey },
  });
});

// a press anywhere in the panel -- also one the panel's own code stops -- told to the page, which never hears it, with
// where (a press on a popup's anchor leaves it open)
window.addEventListener(
  "pointerdown",
  (ev) => {
    pointerAt(ev.clientX, ev.clientY, true);
    if (HOST && window.parent !== window) post({ op: "_pressed", args: { x: ev.clientX, y: ev.clientY } });
  },
  true,
);

let connecting = null;
/** Connected: to the page around the panel (the instance it shows, the theme, the selection, its agents), then over
 * the panel's own connection -- whose id the page is told, to hand the panel what it asks of it. */
function connect() {
  if (connecting) return connecting;
  if (!HOST || window.parent === window)
    return Promise.reject(new Error("not in the dashboard: an app's panel is opened there"));
  if (POPUP) return (connecting = connectPopup());
  connecting = call("_hello", { protocol: PROTOCOL })
    .then(async (got) => {
      if (!compatible(got.protocol, PROTOCOL)) {
        throw new Error(
          `the dashboard speaks protocol ${got.protocol}, this panel's kit ${PROTOCOL}: reload the dashboard`,
        );
      }
      info = Object.freeze({ ...got.instance });
      kit.native = !!got.native;
      kit.spelling = !!got.spelling;
      pageCalls = Array.isArray(got.calls) ? got.calls.map(String) : null;
      if (got.mode) now["ui.mode"] = got.mode;
      if (got.corner !== undefined)
        document.documentElement.style.setProperty("--ag-corner", `${Number(got.corner) || 0}px`);
      kit.actors = got.actors || null;
      kit.actorsAllowed = !!got.actors; // (the page's hello has them for an app asking `actors`)
      now["ui.actors"] = groupActors(kit.actors);
      now["ui.selection"] = got.selection || null;
      if (got.theme) {
        now["ui.theme"] = got.theme;
        applyTheme(got.theme);
      }
      // its own connection: once it is open, ready; refused (an instance the dashboard doesn't know, a server without
      // WebSockets), the page's calls answered still, and the connection tried again till it opens
      await openSocket().then(onOpen_, (e) => {
        console.warn(`${info.label}: ${e.message}: tried again`);
        reopen(1000);
      });
      return galaxia;
    })
    .catch((e) => {
      connecting = null;
      throw e;
    });
  return connecting;
}
/** A popup's frame connected: to the page (the theme, the calls it serves), then -- once the page opens it -- bound
 * to its opener's instance, `galaxia.popup` its own. No connection of its own (it is no panel of the instance). */
function connectPopup() {
  return call("_hello", { protocol: PROTOCOL, popup: true })
    .then(async (got) => {
      if (!compatible(got.protocol, PROTOCOL)) {
        throw new Error(
          `the dashboard speaks protocol ${got.protocol}, this panel's kit ${PROTOCOL}: reload the dashboard`,
        );
      }
      kit.spelling = !!got.spelling;
      pageCalls = Array.isArray(got.calls) ? got.calls.map(String) : null;
      if (got.theme) {
        now["ui.theme"] = got.theme;
        applyTheme(got.theme);
      }
      const v = await whenOpened;
      info = Object.freeze({ ...(v.instance || {}) });
      BOUND.gatherer = info.group || "";
      BOUND.instance = info.id || "";
      now["ui.selection"] = v.selection || null;
      if (v.theme) {
        now["ui.theme"] = v.theme;
        applyTheme(v.theme);
      }
      queueMicrotask(popupSized);
      return galaxia;
    })
    .catch((e) => {
      connecting = null;
      throw e;
    });
}
window.Galaxia = Object.freeze({ connect });
