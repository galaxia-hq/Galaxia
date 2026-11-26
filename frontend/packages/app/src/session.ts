// An app connected: its connection (the protocol's Peer over a Pipe), its handlers, and what serves the dashboard's
// calls of them (the definition's handlers) -- as galaxia_app's Session is.
import { definitionName, Peer, Streamed, type GalaxiaStream, type Incoming, type Message } from "@galaxia/protocol";
import { callerOf, frameOf, instanceOf, Link, Request, Response, ToolResult, type Instance } from "./answers.ts";
import { asGalaxiaError, GalaxiaError, Invalid, NotFound, Refused } from "./errors.ts";
import { Each, Follower, Route } from "./parts.ts";
import type { Pipe } from "./pipe.ts";
import type { Galaxia, Here } from "./types.ts";

type Fn = (...a: never[]) => unknown;
/** What the dashboard puts in a request's query itself, left out of what a GET route is given. */
export const HOST_QUERY = ["_here", "_panel", "gatherer", "instance"];
const decoder = new TextDecoder();
const encoder = new TextEncoder();

/** The handlers registered: each of the definition's that is one function, by its name; a tool's and a schedule's by
 * theirs. */
export interface Handlers {
  tool: Map<string, Fn>;
  scheduled: Map<string, Fn>;
  command: Map<string, Fn>;
  [handler: string]: Fn | Map<string, Fn> | undefined;
}

export class Session {
  readonly name: string;
  readonly label: string;
  readonly peer: Peer;
  readonly pipe: Pipe;
  readonly calls: ReadonlySet<string>;
  readonly protocol: string;
  readonly handlers: Handlers = { tool: new Map(), scheduled: new Map(), command: new Map() };
  readonly routes: Route[] = [];
  readonly followers = new Set<Follower>();
  readonly each = new Set<Each>();
  galaxia!: Galaxia;
  /** Made by the object (object.ts): the object bound to an instance. */
  makeHere!: (instance: Instance) => Here;
  #start: () => void = () => {};
  readonly #started = new Promise<void>((resolve) => {
    this.#start = resolve;
  });

  constructor(name: string, pipe: Pipe, hello: Record<string, unknown>) {
    this.name = name;
    this.pipe = pipe;
    this.label = String(hello.label || "") || name;
    this.protocol = String(hello.protocol || "");
    this.calls = new Set((Array.isArray(hello.calls) ? hello.calls : []).map(String));
    this.peer = new Peer({
      send: (m) => pipe.send(m),
      open: () => pipe.isOpen,
      first: 1,
      what: `${name}'s connection to Galaxia`,
      serve: (call, args, inc) => this.#serving(call, args, inc),
      ready: () => pipe.ready(),
    });
    pipe.each((m: Message) => this.peer.take(m));
    void pipe.closed.then((why) => {
      this.peer.gone(`${name}: ${why}`);
      for (const f of [...this.each, ...this.followers]) f.close();
    });
  }

  /** Its handlers served from now on (galaxia.run()). */
  start(): void {
    this.#start();
  }
  up(): boolean {
    return this.pipe.isOpen;
  }

  /** A call to the dashboard: its answer; its failure a GalaxiaError of its kind. */
  async call(name: string, args: Record<string, unknown>): Promise<unknown> {
    try {
      return await this.peer.ask(name, args).promise;
    } catch (e) {
      throw asGalaxiaError(e);
    }
  }

  /** A call answered by a stream: its items; its failure a GalaxiaError of its kind. */
  stream(name: string, args: Record<string, unknown>): GalaxiaStream<unknown> {
    return this.peer.stream(name, args);
  }

  has(call: string): boolean {
    const n = definitionName(call);
    return this.calls.has(n.startsWith("system.") ? n.slice(7) : n);
  }

  register(handler: string, fn: unknown, key?: string): void {
    if (typeof fn !== "function") throw new Invalid(`${handler}: a function, please`);
    if (key === undefined) this.handlers[handler] = fn as Fn;
    else (this.handlers[handler] as Map<string, Fn>).set(key, fn as Fn);
  }

  route(method: string, path: string, fn: unknown, raw = false): void {
    if (typeof fn !== "function") throw new Invalid(`requests.route: a function, please`);
    const r = new Route(method, path, fn as Fn, raw);
    if (this.routes.some((x) => x.method === r.method && x.path === r.path))
      throw new Invalid(`${r.method} ${r.path}: a route of its already (one function a method and path)`);
    this.routes.push(r);
  }

  /** The object bound to `d` (the instance a handler's call names), which each galaxia.events.on then follows. */
  at(d: unknown): Here {
    const here = this.makeHere(instanceOf(d));
    for (const e of this.each) e.seen(here.instance);
    return here;
  }

  #gone(id: string): void {
    for (const f of this.followers) if (f.instance.id === id) f.close();
    for (const e of this.each) e.gone(id);
  }

  async #serving(call: string, args: Record<string, unknown>, inc: Incoming): Promise<unknown> {
    await this.#started;
    try {
      return await this.serve(call, args, inc);
    } catch (e) {
      if (!(e instanceof GalaxiaError)) console.error(e); // a handler's bug: its call's failure, its trace in the log
      throw e;
    }
  }

  /** A handler of the definition's, called by the dashboard. */
  async serve(call: string, args: Record<string, unknown>, inc: Incoming): Promise<unknown> {
    const h = this.handlers;
    const fn = h[call] as Fn | undefined;
    const run = fn as unknown as (...a: unknown[]) => unknown;
    switch (call) {
      case "tool": {
        const tool = h.tool.get(String(args.tool ?? "")) as ((...a: unknown[]) => unknown) | undefined;
        if (!tool) throw new NotFound(`${String(args.tool)}: not a tool of ${this.name}'s backend`);
        const got = await tool(this.at(args.instance), { ...((args.args as object) || {}) }, callerOf(args.caller));
        return ToolResult.of(got).toJSON();
      }
      case "open": {
        let inst = instanceOf(args.instance);
        const got = fn ? await run(this.makeHere(inst), { ...((args.args as object) || {}) }) : null;
        if (got && typeof got === "object" && !Array.isArray(got)) {
          const g = got as { title?: unknown; data?: unknown };
          inst = instanceOf({
            ...inst,
            ...(g.title !== undefined ? { title: g.title } : {}),
            ...(g.data !== undefined ? { data: g.data } : {}),
          });
        } else if (got !== null && got !== undefined)
          throw new Invalid(`open: answered ${typeof got}; an instance's {title, data}, or nothing`);
        if (this.each.size) setTimeout(() => this.each.forEach((e) => e.seen(inst)), 200).unref?.(); // once kept
        return { ...inst };
      }
      case "close":
      case "sleep": {
        const id = String(((args.instance as { id?: unknown }) || {}).id || "");
        try {
          if (fn) await run(this.makeHere(instanceOf(args.instance)));
        } finally {
          if (call === "close") this.#gone(id);
        }
        return null;
      }
      case "folded":
        if (fn) await run(this.at(args.instance), String(args.was || ""), String(args.title || ""));
        return null;
      case "attached":
      case "detached":
        if (fn) await run(this.at(args.instance), String(args.channel || ""));
        return null;
      case "panel_opened":
      case "panel_closed": {
        const here = this.at(args.instance);
        if (fn) await run(here, String(args.panel || ""));
        return null;
      }
      case "settings_changed":
        if (fn) await run({ ...((args.settings as object) || {}) });
        return null;
      case "guard": {
        const got = fn ? await run(this.at(args.instance), String(args.path || ""), callerOf(args.caller)) : null;
        return got ? String(got) : null;
      }
      case "scheduled": {
        const s = h.scheduled.get(String(args.schedule || "")) as ((due: number) => unknown) | undefined;
        if (!s) return null;
        const got = await s(Number(args.due) || 0);
        return typeof got === "number" ? got : null;
      }
      case "command": {
        const c = h.command.get(String(args.name || "")) as ((target: Record<string, unknown>) => unknown) | undefined;
        if (!c) throw new NotFound(`${String(args.name)}: not a command ${this.name}'s backend runs`);
        const target = args.target && typeof args.target === "object" ? { ...(args.target as object) } : {};
        const got = await c(target as Record<string, unknown>);
        return got === undefined ? null : got;
      }
      case "takes_over":
        return fn ? Math.trunc(Number(await run(instanceOf(args.instance))) || 0) : 1;
      case "request":
        return this.#request(args);
      case "native":
        return this.#native(inc);
    }
    throw new NotFound(`${call}: not a handler of ${this.name}'s`);
  }

  async #request(args: Record<string, unknown>): Promise<unknown> {
    const here = args.instance ? this.at(args.instance) : null;
    const body = args.body instanceof Uint8Array ? args.body : encoder.encode(String(args.body ?? ""));
    const query = Object.fromEntries(Object.entries((args.query as object) || {}).map(([k, v]) => [k, String(v)]));
    const req = new Request(
      String(args.method || "GET"),
      String(args.path || ""),
      query,
      body,
      typeof args.panel === "string" && args.panel ? args.panel : null,
    );
    let r = await this.#routed(here, req);
    if (!r) {
      const fn = this.handlers.request as ((...a: unknown[]) => unknown) | undefined;
      r = fn ? Response.of(await fn(here, req)) : new Response(404, "not found");
    }
    if (r.file) return { status: r.status, headers: r.headers, file: { ...r.file } };
    if (!r.items) return { status: r.status, headers: r.headers, body: r.body };
    const items = r.items,
      events = r.isEvents(),
      framed = r.isFrames(),
      head = { status: r.status, headers: r.headers };
    async function* streamed() {
      yield head;
      for await (const item of items) {
        if (framed) {
          const [h, data] = frameOf(item);
          yield { head: h, data };
        } else if (!events) yield item instanceof Uint8Array ? item : encoder.encode(String(item));
        else if (Array.isArray(item)) yield { event: String(item[0]), data: item[1] };
        else
          yield {
            event: String((item as { event?: unknown }).event || "message"),
            data: (item as { data?: unknown }).data,
          };
      }
    }
    const it = (items as { return?: () => unknown }).return;
    return new Streamed(streamed(), it ? () => void it.call(items) : null);
  }

  /** The request answered by the route its path and method are, if one is; null: none is. */
  async #routed(here: Here | null, req: Request): Promise<Response | null> {
    const found = this.routes.map((r) => [r, r.match(req.path)] as const).filter(([, v]) => v !== null);
    if (!found.length) return null;
    const hit = found.find(([r]) => r.method === req.method.toUpperCase());
    if (!hit) {
      if (this.handlers.request) return null; // (its other methods are the handler's)
      const allowed = [...new Set(found.map(([r]) => r.method))].sort().join(", ");
      return Response.error("invalid", `${req.method} ${req.path}: not a method it takes (${allowed})`, 405);
    }
    const [route, values] = hit;
    let data: unknown;
    if (["GET", "HEAD"].includes(req.method.toUpperCase()))
      data = Object.fromEntries(Object.entries(req.query).filter(([k]) => !HOST_QUERY.includes(k)));
    else if (route.raw) data = req.body;
    else {
      const text = decoder.decode(req.body);
      try {
        data = text.trim() ? JSON.parse(text) : {};
      } catch {
        return Response.error("invalid", `${req.path}: its body is not JSON`);
      }
    }
    try {
      const got = await (route.fn as (...a: unknown[]) => unknown)(here, data, values, req);
      return got instanceof Response ? got : Response.json(got);
    } catch (e) {
      if (e instanceof GalaxiaError) return Response.error(e.kind, e.message);
      console.error(e); // a route's bug: its request's 500, its trace in the log
      return Response.error(
        "error",
        `${req.path}: ${(e as Error)?.name || "Error"}: ${(e as Error)?.message ?? e}`,
        500,
      );
    }
  }

  async #native(inc: Incoming): Promise<unknown> {
    const fn = this.handlers.native as ((link: Link) => unknown) | undefined;
    if (!fn) throw new NotFound(`${this.name} takes no native link`);
    const link = new Link();
    const take = (await fn(link)) as ((text: string | null) => unknown) | null | undefined;
    if (!take) throw new Refused(`${this.name} declined the native link`);
    void (async () => {
      try {
        for await (const text of inc.upstream()) await take(String(text));
      } catch (e) {
        console.error(e);
      } finally {
        try {
          await take(null);
        } catch (e) {
          console.error(e);
        }
        link.close();
      }
    })();
    return new Streamed(link.items(), () => link.close());
  }
}
