// What the browser tests share: Galaxia's Playwright helpers, shipped with it for apps' tests too (application_layer/testing/
// e2e/test.ts: `test` with its checks, the apps' origins, a panel's faked connection, an app's panel's menu, the engines'
// skips, one process for a file's frames...), and, the platform's own tests' alone, the page's stream and its own connection changed on their way
// (chatAs, homeAs, galaxiaAs, galaxiaHeld, galaxiaRouted).
import type { Frame, FrameLocator, Locator, Page, WebSocketRoute } from "@playwright/test";
import { applyHomePatch } from "../src/core/api/home-patch";
import type { HomePatch } from "../src/core/api/types";

export * from "../../../application_layer/testing/e2e/test";
import { panelRouted } from "./panel-as";

// What Chat follows of each actor comes on its panel's own connection -- every agent pane is Chat's panel (apps/chat), in
// a frame of its own, each with its connection (/_galaxia/ws?gatherer=&instance=: an agent pane's, bound to no
// instance) -- the system tier's agents.view: its items {actor} (the actor as the home lists it), {harnesses},
// {detail} -- and Chat's backend's view of its conversation (`chat/<agent>/watch`: frames over the same connection,
// requests.stream), which the routes here name as agents.view's {chat} items (`{channel, group}` its args), as they
// were before Chat's backend made it; what it asks goes on it too (agents.send, ...), but a turn's files, which Chat's
// backend answers over HTTP (`chat/<agent>/files`: named here the call agents.files, {channel, group, turn?, cwd});
// the page's stream (/api/ws) carries the home. One route of those connections for a page (`galaxiaRouted`: each
// agent pane's, and the page's own, /_galaxia/ws), which each helper below adds to: calls taken here (answered, held,
// passed on later), items changed on their way (dropped, sent later), answers changed on their way back.
//
// And Chat's panel itself, where it draws: `chat(page)` the page's own pane's, `paneChat(pane)` any pane's.

type Item = Record<string, unknown>;
type Args = Record<string, unknown>;

/** What a call taken here does next: passed on to the platform (now or later), answered here, or refused here. */
export interface CallGo {
  pass(): void;
  answer(value: unknown): void;
  refuse(kind: string, message: string): void;
  /** answered as a stream, its one item sent (with `bytes`: they in the frame after it, `item`'s {"$bytes": [at, n]}
   * naming them) */
  stream(item: Item, bytes?: Buffer): void;
}

export interface GalaxiaRouted {
  /** each call's args, in order, as the page made them, by the definition's name */
  made: Record<string, Args[]>;
  /** calls taken here: fn(call, args, go, url) -> true if it took it (and then passes, answers or refuses it, or
   * never); `url`, its connection's (the page's own ends /_galaxia/ws) */
  calls: ((call: string, args: Args, go: CallGo, url: string) => boolean)[];
  /** each stream's item changed on its way to the page: fn(call, args, item, later) -> the item (null: not sent now;
   * `later(item)` sends one on that stream later) */
  changes: ((call: string, args: Args, item: Item, later: (item: Item) => void) => Item | null)[];
  /** the platform's answers changed on their way back: fn(call, args, value) -> the value */
  replies: ((call: string, args: Args, value: unknown) => unknown)[];
  /** the streams open on the routed connections now: their connection, call, args, and the last item of each kind the
   * platform sent -- what `again` sends again, changed as the changes change it now */
  open: Map<
    string,
    { socket: WebSocketRoute; id: number; call: string; args: Args; last: Map<string, Item>; wrap?: (i: Item) => Item }
  >;
  /** the connection routed last */
  socket: WebSocketRoute | null;
}
const routes = new WeakMap<Page, GalaxiaRouted>();

const parsed = (m: string | Buffer): Item | null => {
  if (typeof m !== "string") return null;
  try {
    return JSON.parse(m) as Item;
  } catch {
    return null; // not the protocol's
  }
};

/** An item as the changes make it now: null, not sent. */
const changedItem = (r: GalaxiaRouted, call: string, args: Args, item: Item, later: (i: Item) => void): Item | null =>
  r.changes.reduce<Item | null>((got, change) => (got ? change(call, args, got, later) : got), item);

/** What the routes take: each agent pane's connection (Chat's panel's: bound to no instance), and the page's own. */
const AGENT_PANES = /\/_galaxia\/ws(?:$|\?gatherer=&instance=$)/;
/** Chat's backend's view of an agent, as its panel follows it: requests.stream's path. */
const CHAT_WATCH = /^chat\/([^/]+)\/watch$/;
/** Its backend's frames of the view as agents.view's {chat} items, and back. */
const asChat = (item: Item): Item | null =>
  item.head && typeof item.head === "object" && "view" in (item.head as Item)
    ? { chat: (item.head as Item).view }
    : null;
const asFrame = (item: Item): Item => ("chat" in item ? { head: { view: item.chat }, data: null } : item);
let routed = 0;

/** The agent panes' connections (and the page's own) routed through the test: once for the page, each helper adding
 * to it. */
export async function galaxiaRouted(page: Page): Promise<GalaxiaRouted> {
  const had = routes.get(page);
  if (had) return had;
  const r: GalaxiaRouted = { made: {}, calls: [], changes: [], replies: [], open: new Map(), socket: null };
  routes.set(page, r);
  // a turn's files, Chat's backend's over HTTP (its panel's galaxia.request): named here the call agents.files
  await page.route(/\/api\/chat\/[^/?]+\/files(?:\?|$)/, async (route) => {
    const u = new URL(route.request().url());
    const q = u.searchParams;
    const args: Args = {
      channel: decodeURIComponent(u.pathname.split("/").slice(-2)[0]),
      group: q.get("group") ?? "",
      ...(q.has("turn") ? { turn: Number(q.get("turn")) } : {}),
      cwd: q.get("cwd") ?? "",
    };
    (r.made["agents.files"] ||= []).push(args);
    const go: CallGo = {
      // passed on: the platform's answer changed on its way back, as a call's (`replies`)
      pass: () =>
        void (async () => {
          if (!r.replies.length) return route.continue();
          const res = await route.fetch();
          const value = r.replies.reduce((v, change) => change("agents.files", args, v), (await res.json()) as unknown);
          await route.fulfill({ response: res, json: value });
        })().catch(() => {}),
      answer: (value) => void route.fulfill({ json: value ?? null }).catch(() => {}),
      refuse: (kind, message) => void route.fulfill({ status: 409, json: { error: kind, message } }).catch(() => {}),
      stream: () => void route.abort().catch(() => {}),
    };
    if (!r.calls.some((take) => take("agents.files", args, go, u.href))) go.pass();
  });
  await page.routeWebSocket(AGENT_PANES, (ws) => {
    const server = ws.connectToServer();
    const asked = new Map<number, { call: string; args: Args }>(); // this connection's calls, by id
    const conn = `c${++routed}`,
      at = (id: number) => `${conn}:${id}`;
    r.socket = ws;
    ws.onClose(() => {
      for (const [k, s] of r.open) if (s.socket === ws) r.open.delete(k);
    });
    type Call = { id?: number; call?: string; args?: Args; bytes?: number; cancel?: number };
    let withBytes: { m: string; call: Call } | null = null; // a call whose bytes come in the frame after it
    /** Call `call` (its frame `m`, its bytes' frame `data`) offered to the routes' takers, else passed on: its args'
     * {"$bytes": [at, n]} made the text of those bytes. */
    const offer = (call: Call, m: string, data: Buffer | null) => {
      const id = call.id!,
        name = call.call!,
        raw = call.args || {};
      const args = data
        ? Object.fromEntries(
            Object.entries(raw).map(([k, v]) => {
              const b = (v as { $bytes?: [number, number] } | null)?.$bytes;
              return [k, b ? data.subarray(b[0], b[0] + b[1]).toString("utf8") : v];
            }),
          )
        : raw;
      asked.set(id, { call: name, args });
      (r.made[name] ||= []).push(args);
      const go: CallGo = {
        pass: () => {
          server.send(m);
          if (data) server.send(data);
        },
        answer: (value) => ws.send(JSON.stringify({ reply: id, value: value ?? null })),
        refuse: (kind, message) => ws.send(JSON.stringify({ reply: id, error: kind, message })),
        stream: (item, bytes) => {
          ws.send(JSON.stringify({ reply: id, stream: true }));
          ws.send(JSON.stringify(bytes ? { stream: id, item, bytes: bytes.length } : { stream: id, item }));
          if (bytes) ws.send(bytes);
        },
      };
      if (!r.calls.some((take) => take(name, args, go, ws.url()))) go.pass();
    };
    ws.onMessage((m) => {
      if (typeof m !== "string" && withBytes) {
        const held = withBytes;
        withBytes = null;
        return offer(held.call, held.m, m);
      }
      const call = parsed(m) as Call | null;
      if (call && call.id !== undefined && call.call && typeof m === "string") {
        if (call.bytes)
          withBytes = { m, call }; // (held till its bytes come)
        else offer(call, m, null);
        return;
      }
      if (call && call.cancel !== undefined) r.open.delete(at(call.cancel));
      server.send(m);
    });
    server.onMessage((m) => {
      const got = parsed(m) as {
        stream?: unknown;
        reply?: number;
        item?: Item;
        value?: unknown;
        bytes?: number;
      } | null;
      if (got && got.reply !== undefined && got.stream === true) {
        const c = asked.get(got.reply);
        const watch = c && c.call === "requests.stream" ? CHAT_WATCH.exec(String(c.args.path ?? "")) : null;
        if (watch && c) {
          // Chat's backend's view, named as agents.view's {chat}: its channel and group
          const group = String(((c.args.query as Args | undefined) || {}).group ?? "");
          const args = { channel: decodeURIComponent(watch[1]), group };
          r.open.set(at(got.reply), {
            socket: ws,
            id: got.reply,
            call: "agents.view",
            args,
            last: new Map(),
            wrap: asFrame,
          });
        } else if (c)
          r.open.set(at(got.reply), { socket: ws, id: got.reply, call: c.call, args: c.args, last: new Map() });
      } else if (got && got.reply !== undefined && "value" in got && !got.bytes && r.replies.length) {
        const c = asked.get(got.reply);
        if (c) {
          const value = r.replies.reduce((v, change) => change(c.call, c.args, v), got.value);
          return ws.send(JSON.stringify({ ...got, value }));
        }
      } else if (got && typeof got.stream === "number" && got.item && typeof got.item === "object" && !got.bytes) {
        const id = got.stream,
          s = r.open.get(at(id));
        const came = s?.wrap ? asChat(got.item) : got.item;
        if (s && came) {
          const wrap = s.wrap || ((i: Item) => i);
          for (const k of Object.keys(came)) s.last.set(k, { [k]: came[k] });
          const later = (item: Item) => {
            if (r.open.get(at(id)) === s) ws.send(JSON.stringify({ stream: id, item: wrap(item) }));
          };
          const item = changedItem(r, s.call, s.args, came, later);
          if (item) ws.send(JSON.stringify({ ...got, item: wrap(item) }));
          return;
        }
      } else if (got && typeof got.stream === "number" && !("item" in got)) r.open.delete(at(got.stream));
      ws.send(m);
    });
  });
  return r;
}

/** The last item of each stream of `call` (of kind `kind`: "chat", "actor") sent to the page again, as the changes
 * change it now. */
export function againItems(r: GalaxiaRouted, call: string, kind: string): void {
  for (const s of r.open.values()) {
    const last = s.call === call ? s.last.get(kind) : undefined;
    const send = (item: Item) =>
      s.socket.send(JSON.stringify({ stream: s.id, item: (s.wrap || ((i: Item) => i))(item) }));
    const item = last && changedItem(r, s.call, s.args, structuredClone(last), send);
    if (item) send(item);
  }
}

/** What Chat shows of each actor (agents.view's `chat`: Chat's backend's view) passed through `change` on its way --
 * with the stream's args, which say whose it is ({channel, group}); `again()` sends the latest again, changed as
 * `change` changes it now. */
export async function chatAs(
  page: Page,
  change: (view: Record<string, unknown>, args: Args) => Record<string, unknown>,
) {
  const r = await galaxiaRouted(page);
  r.changes.push((call, args, item) =>
    call === "agents.view" && item.chat && typeof item.chat === "object"
      ? { ...item, chat: change(item.chat as Record<string, unknown>, args) }
      : item,
  );
  return { again: () => againItems(r, "agents.view", "chat") };
}

/** What a function of galaxiaAs's answers returns to pass its call on to the platform after all. */
export const PASS = Symbol("passed on");

/** The page's own connection (/_galaxia/ws: its `galaxia`, core/api/galaxia.ts) passed through to the server, but each
 * call `answers` names (as the definition does: "agents.interrupt") answered here -- fn(args) -> its value, or PASS:
 * passed on after all; thrown, refused (a Refusal: by its kind) -- and every call's args kept, in order (`made(call)`). */
export async function galaxiaAs(page: Page, answers: Record<string, (args: Args) => unknown>) {
  const r = await galaxiaRouted(page);
  r.calls.push((call, args, go) => {
    if (!(call in answers)) return false;
    let value: unknown;
    try {
      value = answers[call](args);
    } catch (e) {
      go.refuse((e as { kind?: string }).kind || "refused", String((e as Error).message || e));
      return true;
    }
    if (value === PASS) return false;
    go.answer(value);
    return true;
  });
  return { made: (call: string) => r.made[call] || [] };
}

/** Calls the page makes on its own connection (agents.files, ...) held while `held(call, args)` says so: never passed
 * on, never answered -- a load held up, as one whose answer never comes -- or, a number, passed on that many ms later. */
export async function galaxiaHeld(page: Page, held: (call: string, args: Args) => boolean | number) {
  const r = await galaxiaRouted(page);
  r.calls.push((call, args, go) => {
    const hold = held(call, args);
    if (typeof hold === "number") setTimeout(() => go.pass(), hold);
    return hold !== false;
  });
  return { made: (call: string) => r.made[call] || [] };
}

/** Each item of a stream of the page's own connection that `dropped(call, item)` says dropped on its way: never sent
 * to the page. */
export async function galaxiaDropped(page: Page, dropped: (call: string, item: Item) => boolean): Promise<void> {
  const r = await galaxiaRouted(page);
  r.changes.push((call, _args, item) => (dropped(call, item) ? null : item));
}

/** A stream's home as the server has sent it so far, with its `v`: its `home`, then each `home-patch` made into it
 * (`had`, the one before it); undefined for another event, or a patch before any home. */
export function homeSent(
  had: Record<string, unknown> | undefined,
  name: string,
  data: string,
): Record<string, unknown> | undefined {
  if (name === "home") return JSON.parse(data);
  if (name !== "home-patch" || !had) return undefined;
  const patch = JSON.parse(data) as HomePatch;
  return { ...applyHomePatch(had, patch.changes), v: patch.v };
}

type ListedHome = { gatherers?: { name: string; agents: { channel: string }[] }[] };

/** The page's homes as the server sends them, each passed through `change` -- its patches made into the home, and the
 * home sent whole -- the list's (the Sidebar's) the same, and the actor as Chat's stream lists it (agents.view's `actor`) as `change` makes it in that home;
 * `again()` sends the latest again, changed as `change` changes it now -- once the stream has sent one (`sent()`): the
 * page's first home comes from /api/home, and the stream sends one only when the home changes. */
export async function homeAs(page: Page, change: (home: Record<string, unknown>) => Record<string, unknown>) {
  const last = new Map<string, Record<string, unknown>>();
  let socket: WebSocketRoute | null = null;
  await page.routeWebSocket(/\/api\/ws$/, (ws) => {
    socket = ws;
    const server = ws.connectToServer();
    server.onMessage((m) => {
      const [id, name, ...data] = typeof m === "string" ? m.split("\n") : [];
      const home = homeSent(last.get(id), name, data.join("\n"));
      if (!home) return ws.send(m);
      last.set(id, home);
      ws.send(`${id}\nhome\n${JSON.stringify(change(structuredClone(home)))}`);
    });
  });
  // the actor and the harnesses as `change` makes them in a home: the latest the stream sent, else one of their own
  const r = await listedAs(page, change, () => [...last.values()].pop());
  // and the home the list follows (the Sidebar's own home.watch, on its connection: panel-as.ts)
  const side = await panelRouted(page, "sidebar");
  side.change.push(change);
  return {
    again: () => {
      for (const [id, h] of last) socket?.send(`${id}\nhome\n${JSON.stringify(change(structuredClone(h)))}`);
      againItems(r, "agents.view", "actor");
      againItems(r, "agents.view", "harnesses");
      side.again();
    },
    sent: () => last.size > 0,
  };
}

/** A home as a test changes it: JSON, read as it comes. */
type LooseHome = ReturnType<typeof JSON.parse>;
/** The home as the page reads it first (its /api/home) and as the list follows it (the Sidebar's home.watch, on its own
 * connection: panel-as.ts) passed through `change` -- for a test that changes the home the page opens on. */
export async function homeRouted(page: Page, change: (home: LooseHome) => LooseHome) {
  await page.route("**/api/home", async (route) => {
    await route.fulfill({ json: change(await (await route.fetch()).json()) });
  });
  (await panelRouted(page, "sidebar")).change.push(change);
}

/** What Chat's stream lists of an actor -- agents.view's `actor` (the actor as the home lists it) and `harnesses` (the
 * harnesses' facts, the home's) -- as `change` makes them in a home: `home()`'s (one the page has: the test's), else one
 * of the actor's group and the harnesses alone. For a test that changes the page's home (its /api/home, its stream's:
 * homeAs), so Chat lists the actor as the page does. A home `change` cannot change (it throws): as it came. */
export async function listedAs(
  page: Page,
  change: (home: Record<string, unknown>) => Record<string, unknown>,
  home: () => Record<string, unknown> | undefined = () => undefined,
): Promise<GalaxiaRouted> {
  const r = await galaxiaRouted(page);
  let known: { info?: unknown; default?: unknown } = {}; // the harnesses' facts as the platform sent them last
  r.changes.push((call, args, item) => {
    if (call !== "agents.view" || !(item.actor || item.harnesses)) return item;
    const group = String(args.group ?? "");
    const had = home() as (ListedHome & Record<string, unknown>) | undefined;
    const made = structuredClone(had && had.gatherers ? had : { gatherers: [] }) as ListedHome &
      Record<string, unknown>;
    const facts = item.harnesses as { info?: unknown; default?: unknown } | undefined;
    if (facts) known = facts;
    // (a home's harnesses, for a change that reads them: the facts sent, those sent before, or the home's)
    if (facts || !made.harness_info)
      Object.assign(made, {
        harness_info: structuredClone(known.info ?? {}),
        harness_default: known.default ?? "",
      });
    const actor = item.actor as { channel: string } | undefined;
    let g = made.gatherers!.find((x) => x.name === group);
    if (!g) made.gatherers!.push((g = { name: group, agents: [] }));
    if (actor) g.agents = [...g.agents.filter((a) => a.channel !== actor.channel), structuredClone(actor)];
    let now: ListedHome & Record<string, unknown>;
    try {
      now = change(made) as ListedHome & Record<string, unknown>;
    } catch {
      return item; // (a change for another home's groups)
    }
    if (facts) return { ...item, harnesses: { info: now.harness_info, default: now.harness_default } };
    return {
      ...item,
      actor: now.gatherers?.find((x) => x.name === group)?.agents.find((a) => a.channel === actor!.channel) ?? null,
    };
  });
  return r;
}

/** Chat's panel in pane `pane` (a locator of a `.pane`): the frame its view is drawn in (apps/chat). */
export const paneChat = (pane: Locator): FrameLocator => pane.frameLocator("iframe.app-frame");
/** Chat's panel in the page's own pane (#pane-here). */
export const chat = (page: Page): FrameLocator => paneChat(page.locator("#pane-here"));
/** A minimized pane's card of its whole conversation: a popup of Chat's ("lines"), its own page in a frame over the
 * page (the popup open, not the frame kept ready). */
export const chatCard = (page: Page): Locator =>
  page.locator(".app-popup:not(.waiting)").frameLocator("iframe").locator(".mh-card");
/** The document of Chat's panel in the page's own pane -- its frame, aimed at each actor the page picks, not made anew
 * -- to run a script in. */
export async function chatDocument(page: Page): Promise<Frame> {
  const frame = await (await page.locator("#pane-here iframe.app-frame").elementHandle())?.contentFrame();
  if (!frame) throw new Error("no Chat in the page's own pane");
  return frame;
}
