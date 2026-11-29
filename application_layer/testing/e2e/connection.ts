// The page's own connection to Galaxia -- its WebSocket to its own origin, /_galaxia/ws: the compositor's `galaxia`, which
// the system tier answers -- routed through a browser test, once for a page (`pageRouted`), each helper adding to it:
// two routes of one WebSocket do not combine (Playwright hands a connection to the route added last alone). Calls taken
// here (answered, refused, held, passed on later or with arguments of their own), each stream's items changed on their
// way to the page (dropped, sent later), the platform's answers changed on their way back; the rest passed on as they
// came. test.ts's `fakePanelSocket` adds to it, as do the helpers below, for an app's own tests: the page's opens of an
// app's instance (`opensAs`) and its lists of the apps (`appsListedAs`). Galaxia's own browser tests route the agents'
// panes' connections (Chat's panel's) through the same takers and changes (its frontend/compositor/e2e/test.ts's
// galaxiaRouted). Re-exported by test.ts.
import type { Page, WebSocketRoute } from "./pw";

export type Args = Record<string, unknown>;
export type Item = Record<string, unknown>;

/** What a call taken here does next: passed on to the platform (now or later), answered here, or refused here. */
export interface CallGo {
  /** passed on to the platform; `args`: with these in place of its own (a call carrying no bytes) */
  pass(args?: Args): void;
  answer(value: unknown): void;
  refuse(kind: string, message: string): void;
  /** answered as a stream, its one item sent (with `bytes`: they in the frame after it, `item`'s {"$bytes": [at, n]}
   * naming them) */
  stream(item: Item, bytes?: Buffer): void;
}

/** A stream open on a routed connection: its connection, its id there, its call and args (as a `StreamAs` names it),
 * and the last item of each kind the platform sent -- what `againItems` sends again. */
export interface OpenStream {
  socket: WebSocketRoute;
  id: number;
  call: string;
  args: Args;
  last: Map<string, Item>;
  /** (a stream followed as another: StreamAs) its item as the other's, null: not one of them; and back */
  item?: (raw: Item) => Item | null;
  wrap?: (item: Item) => Item;
}

/** The routed connections of a page: what each helper added to them. */
export interface Routed {
  /** each call's args, in order, as the page made them, by the definition's name */
  made: Record<string, Args[]>;
  /** calls taken here: fn(call, args, go, url) -> true if it took it (and then passes, answers or refuses it, or
   * never); `url`, its connection's (the page's own: `isPageOwn`). Tried in the order they were added. */
  calls: ((call: string, args: Args, go: CallGo, url: string) => boolean)[];
  /** each stream's item changed on its way to the page: fn(call, args, item, later) -> the item (null: not sent now;
   * `later(item)` sends one on that stream later) */
  changes: ((
    call: string,
    args: Args,
    item: Item,
    later: (item: Item) => void,
  ) => Item | null)[];
  /** the platform's answers changed on their way back: fn(call, args, value, url) -> the value */
  replies: ((
    call: string,
    args: Args,
    value: unknown,
    url: string,
  ) => unknown)[];
  /** the streams open on the routed connections now, by connection and id */
  open: Map<string, OpenStream>;
  /** the connection routed last */
  socket: WebSocketRoute | null;
}

/** A stream a call opens, followed here as another's (Galaxia's own tests: Chat's backend's view of an agent as the
 * system tier's agents.view): that call and its args, its items as that call's (null: not one), and back. */
export interface StreamAs {
  call: string;
  args: Args;
  item(raw: Item): Item | null;
  wrap(item: Item): Item;
}

/** Whether `url` is the page's own connection: /_galaxia/ws with no query (a panel's names its group and instance). */
export const isPageOwn = (url: string | URL): boolean => {
  const u = typeof url === "string" ? new URL(url) : url;
  return u.pathname === "/_galaxia/ws" && !u.search;
};

const parsed = (m: string | Buffer): Item | null => {
  if (typeof m !== "string") return null;
  try {
    return JSON.parse(m) as Item;
  } catch {
    return null; // not the protocol's
  }
};

/** An item as the changes make it now: null, not sent. */
const changedItem = (
  r: Routed,
  call: string,
  args: Args,
  item: Item,
  later: (i: Item) => void,
): Item | null =>
  r.changes.reduce<Item | null>(
    (got, change) => (got ? change(call, args, got, later) : got),
    item,
  );

let routed = 0;

/** Connection `ws` (as a routeWebSocket hands it) routed through `r`: each call offered to its takers, else passed on;
 * each stream's items through its changes; each answer through its replies. `streamAs`: a stream to follow as
 * another's. */
export function routeSocket(
  r: Routed,
  ws: WebSocketRoute,
  streamAs?: (call: string, args: Args) => StreamAs | null,
): void {
  const server = ws.connectToServer();
  const asked = new Map<number, { call: string; args: Args }>(); // this connection's calls, by id
  const conn = `c${++routed}`,
    at = (id: number) => `${conn}:${id}`;
  r.socket = ws;
  ws.onClose(() => {
    for (const [k, s] of r.open) if (s.socket === ws) r.open.delete(k);
  });
  type Call = {
    id?: number;
    call?: string;
    args?: Args;
    bytes?: number;
    cancel?: number;
  };
  let withBytes: { m: string; call: Call } | null = null; // a call whose bytes come in the frame after it
  /** Call `call` (its frame `m`, its bytes' frame `data`) offered to the takers, else passed on: its args'
   * {"$bytes": [at, n]} made the text of those bytes. */
  const offer = (call: Call, m: string, data: Buffer | null) => {
    const id = call.id!,
      name = call.call!,
      raw = call.args || {};
    const args = data
      ? Object.fromEntries(
          Object.entries(raw).map(([k, v]) => {
            const b = (v as { $bytes?: [number, number] } | null)?.$bytes;
            return [
              k,
              b ? data.subarray(b[0], b[0] + b[1]).toString("utf8") : v,
            ];
          }),
        )
      : raw;
    asked.set(id, { call: name, args });
    (r.made[name] ||= []).push(args);
    const go: CallGo = {
      pass: (own) => {
        if (own && !data) {
          asked.set(id, { call: name, args: own });
          return server.send(JSON.stringify({ ...call, args: own }));
        }
        server.send(m);
        if (data) server.send(data);
      },
      answer: (value) =>
        ws.send(JSON.stringify({ reply: id, value: value ?? null })),
      refuse: (kind, message) =>
        ws.send(JSON.stringify({ reply: id, error: kind, message })),
      stream: (item, bytes) => {
        ws.send(JSON.stringify({ reply: id, stream: true }));
        ws.send(
          JSON.stringify(
            bytes
              ? { stream: id, item, bytes: bytes.length }
              : { stream: id, item },
          ),
        );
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
      const as = c && streamAs ? streamAs(c.call, c.args) : null;
      if (c)
        r.open.set(at(got.reply), {
          socket: ws,
          id: got.reply,
          call: as ? as.call : c.call,
          args: as ? as.args : c.args,
          last: new Map(),
          ...(as ? { item: as.item, wrap: as.wrap } : {}),
        });
    } else if (
      got &&
      got.reply !== undefined &&
      "value" in got &&
      !got.bytes &&
      r.replies.length
    ) {
      const c = asked.get(got.reply);
      if (c) {
        const value = r.replies.reduce(
          (v, change) => change(c.call, c.args, v, ws.url()),
          got.value,
        );
        return ws.send(JSON.stringify({ ...got, value }));
      }
    } else if (
      got &&
      typeof got.stream === "number" &&
      got.item &&
      typeof got.item === "object" &&
      !got.bytes
    ) {
      const id = got.stream,
        s = r.open.get(at(id));
      const came = s?.item ? s.item(got.item) : got.item;
      if (s && came) {
        const wrap = s.wrap || ((i: Item) => i);
        for (const k of Object.keys(came)) s.last.set(k, { [k]: came[k] });
        const later = (item: Item) => {
          if (r.open.get(at(id)) === s)
            ws.send(JSON.stringify({ stream: id, item: wrap(item) }));
        };
        const item = changedItem(r, s.call, s.args, came, later);
        if (item) ws.send(JSON.stringify({ ...got, item: wrap(item) }));
        return;
      }
    } else if (got && typeof got.stream === "number" && !("item" in got))
      r.open.delete(at(got.stream));
    ws.send(m);
  });
}

const routes = new WeakMap<Page, Promise<Routed>>();

/** The page's own connection routed through the test (set before the page opens): once for the page, each helper
 * adding to the same takers and changes. */
export function pageRouted(page: Page): Promise<Routed> {
  const had = routes.get(page);
  if (had) return had;
  const r: Routed = {
    made: {},
    calls: [],
    changes: [],
    replies: [],
    open: new Map(),
    socket: null,
  };
  const made = page
    .routeWebSocket(
      (url) => isPageOwn(url),
      (ws) => routeSocket(r, ws),
    )
    .then(() => r);
  routes.set(page, made);
  return made;
}

/** The last item of each stream of `call` (of kind `kind`: an item's key) sent to the page again, as the changes change
 * it now. */
export function againItems(r: Routed, call: string, kind: string): void {
  for (const s of r.open.values()) {
    const last = s.call === call ? s.last.get(kind) : undefined;
    const send = (item: Item) =>
      s.socket.send(
        JSON.stringify({
          stream: s.id,
          item: (s.wrap || ((i: Item) => i))(item),
        }),
      );
    const item =
      last && changedItem(r, s.call, s.args, structuredClone(last), send);
    if (item) send(item);
  }
}

/** The page's opens of an app's instance -- the system tier's apps.open on its own connection: {app, group, folder?,
 * channel?, reuse?, args?} -- each handed to `open`, which takes it (true) and answers it (`go.answer(instance)`: the
 * platform never asked), passes it on (`go.pass()`, or `go.pass(args)`: with arguments of its own) or refuses it; or
 * leaves it (false): passed on as it came. The page's own places' apps (Settings, the Sidebar: group "") are opened so
 * too. Set before the page opens. */
export async function opensAs(
  page: Page,
  open: (args: Args, go: CallGo) => boolean,
): Promise<void> {
  (await pageRouted(page)).calls.push(
    (call, args, go, url) =>
      call === "apps.open" && isPageOwn(url) && open(args, go),
  );
}

/** A list of the apps as a test changes it: JSON, read as it comes. */
type Listed = ReturnType<typeof JSON.parse>;
/** The page's lists of the apps -- the system tier's apps.list on its own connection: {apps, broken, ...} -- changed on
 * their way back: fn(answer, group) -> the answer. `group`: the group whose open instances, agents attached to each and
 * tasks it lists too (`instances`, `attached`, `tasks`); undefined, the apps found alone (`apps`: their manifests). Set
 * before the page opens. */
export async function appsListedAs(
  page: Page,
  change: (got: Listed, group: string | undefined) => unknown,
): Promise<void> {
  (await pageRouted(page)).replies.push((call, args, value, url) =>
    call === "apps.list" && isPageOwn(url) && value && typeof value === "object"
      ? change(
          structuredClone(value),
          typeof args.group === "string" && args.group ? args.group : undefined,
        )
      : value,
  );
}
