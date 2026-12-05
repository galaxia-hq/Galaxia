// THE FRONT (DESIGN.md, step 15, section 2): the only part that speaks HTTP and WebSockets -- a listener on the page's
// port and on each app's (ports.ts), the own-page rules (ownpage.ts), files (files.ts: the page, the kit, panels'
// files, marks, avatars), the sockets' transport (sockets.ts: each socket handed to the gate as a connection), the
// desktop link (desktop.ts). The routes a part registers on the platform's own origin (`routes.add`), each its own;
// what no part answers yet that the Python server answered, "not here yet" (routes.ts). One handler for every port: a
// request is the page's origin's, or the app's whose port it came in on (origins.ts).
//
//   new Http(o); await front.start() -> its address; front.listenApps(names); front.close()
import http from "node:http";
import type { Duplex } from "node:stream";
import { WebSocketServer, type WebSocket } from "ws";
import type { Bound, Instances, Sockets } from "../../interfaces/dispatch.ts";
import type { AppApiRequest, Req, Res, Routes } from "../../interfaces/http.ts";
import type { InstalledApps } from "../../interfaces/installer.ts";
import type { Built } from "../../shared/build_paths.ts";
import type { Home } from "../../shared/home_folder.ts";
import { dumps, failure, HttpError, send } from "../../shared/http_answers.ts";
import { desktopLink, NO_NATIVE_LINK, type NativeLink } from "./desktop_link.ts";
import { addPageFiles } from "./page_files.ts";
import { APP_MAX_BODY, panelFiles, plain } from "./app_origins.ts";
import { MAX_BODY, namedHere, ownPageSocket, refusal } from "./own_page.ts";
import { HOST, listenOn, Ports } from "./app_ports.ts";
import { firstValues, Router } from "./router.ts";
import { serveFile } from "./file_ranges.ts";
import { follow, SocketTransport } from "./socket_frames.ts";

export const PATH = "/_galaxia/ws";
/** (step 28) where an app Galaxia did not start connects, on the page's port */
export const APPS_CONNECT = "/apps/connect";
/** a page on the host's own machine (the addresses a loopback request comes from) */
export const LOOPBACK = new Set(["127.0.0.1", "::1", "localhost", "::ffff:127.0.0.1"]);
/** how long a connection is kept open with nothing asked: a terminal's keys reuse it */
export const IDLE_SECONDS = 120;
/** the largest request line and headers taken (a long query) */
export const MAX_HEAD = 1 << 20;

export interface HttpOptions {
  host: string;
  port: number;
  home: Home;
  built: Built;
  installed: InstalledApps;
  sockets: Sockets;
  /** an instance a panel's socket names, found (relationships/'s, step 15.3) */
  instances: Instances;
  /** the control routes are a test's (--test-control) */
  testControl?: boolean;
  native?: NativeLink;
  /** an app's backend's routes, on its own origin (apps/'s): none, "not here yet" */
  appApi?: (r: AppApiRequest) => Promise<Res>;
}

export class Http implements Routes {
  readonly o: HttpOptions;
  readonly router = new Router();
  readonly ports: Ports;
  readonly wss = new WebSocketServer({
    noServer: true,
    perMessageDeflate: false,
    maxPayload: APP_MAX_BODY * 2,
  });
  private servers: http.Server[] = [];
  /** the address it listens on, as a request's Host may name it */
  listening = "";
  port = 0;
  url = "";

  constructor(o: HttpOptions) {
    this.o = o;
    this.ports = new Ports(o.home.portsFile);
    addPageFiles(this.router, o.built, o.installed);
  }

  /** A part's route on the platform's own origin (module doc). */
  add(
    methods: string | readonly string[],
    path: string,
    handler: (req: Req) => Res | Promise<Res>,
    owner: string,
  ): void {
    this.router.add(methods, path, handler, owner);
  }

  /** Listening on its own port, and each found app's: its address (http://host:port). The routes no part registered
   * that the Python server answers, "not here yet", after every part's own. */
  async start(): Promise<string> {
    this.port = await listenOn(this.server(), this.o.port, this.o.host);
    const host = this.o.host;
    this.listening = host;
    const shown = ["", "0.0.0.0", "::"].includes(host) ? "127.0.0.1" : host;
    this.url = shown.includes(":") ? `http://[${shown}]:${this.port}` : `http://${shown}:${this.port}`;
    await this.listenApps([...this.o.installed.found().apps.keys()]);
    return this.url;
  }

  /** A port listened on for each app of `names` that has none yet (ports.ts). */
  listenApps(names: Iterable<string>): Promise<string[]> {
    return this.ports.listen(names, () => this.server());
  }

  /** The app's panel's origin (null: none yet). */
  origin(app: string): string | null {
    return this.ports.origin(app);
  }

  close(): Promise<void> {
    for (const ws of this.wss.clients) ws.terminate();
    return Promise.all(
      this.servers.map(
        (s) =>
          new Promise<void>((resolve) => {
            s.close(() => resolve());
            s.closeAllConnections();
          }),
      ),
    ).then(() => undefined);
  }

  private server(): http.Server {
    const s = http.createServer({ maxHeaderSize: MAX_HEAD, keepAliveTimeout: IDLE_SECONDS * 1000 }, (req, res) => {
      void this.request(req, res);
    });
    s.keepAliveTimeout = IDLE_SECONDS * 1000;
    s.headersTimeout = 0;
    s.requestTimeout = 0;
    s.on("upgrade", (req, socket, head) => this.upgrade(req, socket, head));
    s.on("clientError", (_err, socket) => socket.destroy());
    this.servers.push(s);
    return s;
  }

  // -- HTTP

  private async request(req: http.IncomingMessage, res: http.ServerResponse): Promise<void> {
    let answered: Res & { close?: boolean };
    try {
      const app = this.ports.nameAt(req.socket.localPort ?? 0);
      answered = app ? await this.appRequest(app, req) : await this.pageRequest(req);
    } catch (err) {
      answered = failure(500, `${(err as Error)?.name || "Error"}: ${(err as Error)?.message ?? err}`);
    }
    if (answered.stream) return this.streamed(res, answered);
    if (answered.file) {
      try {
        await serveFile(req, res, answered);
      } catch (err) {
        if (!res.headersSent) {
          const failed = failure(500, `${(err as Error)?.name || "Error"}: ${(err as Error)?.message ?? err}`);
          res.statusCode = failed.status;
          for (const [k, v] of Object.entries(failed.headers)) res.setHeader(k, v);
          res.end(failed.body);
        } else res.destroy();
      }
      return;
    }
    res.statusCode = answered.status;
    for (const [k, v] of Object.entries(answered.headers)) res.setHeader(k, v);
    res.setHeader("content-length", answered.body.length);
    if (answered.close) res.setHeader("connection", "close");
    res.end(answered.body);
    if (answered.close) res.once("finish", () => req.socket.destroy());
  }

  /** An answer sent piece by piece as each comes, until its pieces end or the other side goes; its `close()` once it is
   * over however. */
  private async streamed(res: http.ServerResponse, answered: Res): Promise<void> {
    const s = answered.stream as NonNullable<Res["stream"]>;
    res.statusCode = answered.status;
    for (const [k, v] of Object.entries(answered.headers)) res.setHeader(k, v);
    res.flushHeaders();
    const it = s.pieces[Symbol.asyncIterator]();
    let gone = false;
    res.on("close", () => {
      gone = true;
      void it.return?.();
    });
    try {
      for (;;) {
        const got = await it.next();
        if (got.done || gone) break;
        if (!res.write(got.value))
          await new Promise<void>((ok) => (res.writableNeedDrain ? res.once("drain", ok).once("close", ok) : ok()));
      }
    } catch {
      // (its producer's failure: the body cut off where it was)
    } finally {
      try {
        s.close?.();
      } catch {
        // (its own)
      }
      if (!gone) res.end();
    }
  }

  private parts(req: http.IncomingMessage): {
    path: string;
    query: Record<string, string>;
    headers: Record<string, string>;
  } {
    const raw = req.url || "/";
    const q = raw.indexOf("?");
    let p = q < 0 ? raw : raw.slice(0, q);
    try {
      p = decodeURIComponent(p);
    } catch {
      // (left as it came)
    }
    if (p.startsWith("//")) p = "/" + p.replace(/^\/+/, "");
    const headers: Record<string, string> = {};
    for (const [k, v] of Object.entries(req.headers)) if (v !== undefined) headers[k] = Array.isArray(v) ? v[0] : v;
    return {
      path: p,
      query: firstValues(q < 0 ? "" : raw.slice(q + 1)),
      headers,
    };
  }

  private async pageRequest(req: http.IncomingMessage): Promise<Res & { close?: boolean }> {
    const { path, query, headers } = this.parts(req);
    const method = req.method || "GET";
    const refused = refusal(method, headers, this.listening);
    if (refused) {
      req.resume();
      const res =
        refused.json !== undefined
          ? failure(refused.status, refused.json)
          : send(refused.status, refused.text ?? "", "text/plain");
      return { ...res, close: refused.close };
    }
    const body = method === "GET" ? Buffer.alloc(0) : await readBody(req, MAX_BODY);
    const hungUp = new AbortController(); // (its connection closed before it is answered: Req's `gone`)
    const close = () => hungUp.abort("hung up");
    req.socket.once("close", close);
    const r: Req = {
      method,
      path,
      query,
      headers,
      params: {},
      body,
      port: this.port,
      client: req.socket.remoteAddress || "",
      gone: hungUp.signal,
    };
    try {
      return await this.router.handle(r);
    } catch (err) {
      if (err instanceof HttpError) return failure(err.status, err.message, err.more);
      return failure(500, `${(err as Error)?.name || "Error"}: ${(err as Error)?.message ?? err}`);
    } finally {
      req.socket.removeListener("close", close);
    }
  }

  private async appRequest(app: string, req: http.IncomingMessage): Promise<Res> {
    const { path, headers } = this.parts(req);
    const method = req.method || "GET";
    if (!namedHere(headers.host, this.listening)) return plain(403, "only the platform's own page may do that");
    const m = this.o.installed.found().apps.get(app);
    if (!m) return plain(404, "no such app");
    const origin = this.ports.origin(app);
    if (path === "/api" || path.startsWith("/api/")) {
      if (method !== "GET" && headers.origin !== origin) return plain(403, "only the app's own panel may do that");
      let body: Buffer;
      try {
        body = await readBody(req, APP_MAX_BODY);
      } catch {
        return plain(413, "too large a request");
      }
      if (!this.o.appApi) return failure(501, `${app}'s backend: none here`);
      const raw = req.url || "/";
      return this.o.appApi({
        app,
        method,
        path: path === "/api" ? "" : path.slice("/api/".length),
        query: raw.includes("?") ? raw.slice(raw.indexOf("?") + 1) : "",
        headers,
        body,
        client: req.socket.remoteAddress || "",
        port: this.port,
      });
    }
    req.resume();
    return panelFiles(m, method, path, this.o.built.kit, this.port);
  }

  // -- WebSockets

  private upgrade(req: http.IncomingMessage, socket: Duplex, head: Buffer): void {
    const { path, headers } = this.parts(req);
    const raw = req.url || "/";
    const query = new URLSearchParams(raw.includes("?") ? raw.slice(raw.indexOf("?") + 1) : "");
    const app = this.ports.nameAt(req.socket.localPort ?? 0);
    const refuse = () => {
      socket.write("HTTP/1.1 403 Forbidden\r\nconnection: close\r\ncontent-length: 0\r\n\r\n");
      socket.destroy();
    };
    if (app) {
      // an app's panel's own connection: on its port, to this host as named, from its own origin, naming an instance
      // of that app open in its group -- or none, an agent pane's (an app whose panels are agent panes)
      if (path !== PATH || !namedHere(headers.host, this.listening) || headers.origin !== this.ports.origin(app))
        return refuse();
      const name = hostOf(headers.host) || "127.0.0.1";
      const accept = (instance: Bound | null) =>
        this.wss.handleUpgrade(req, socket, head, (ws) => {
          const t = new SocketTransport(ws);
          const c = this.o.sockets.panel(
            app,
            instance,
            t,
            `http://${name}:${this.port}`,
            LOOPBACK.has(req.socket.remoteAddress || ""),
          );
          if (!c) return ws.close(1008);
          follow(ws, c);
        });
      const named = query.get("instance");
      if (named) {
        // (its group read first where this platform has not read it yet: a page reloaded after a restart opens its
        // panels before anything else asks of their groups)
        this.o.instances.found(app, { id: named, gatherer: query.get("gatherer") || "" }).then(accept, refuse);
        return;
      }
      if (!this.agentPane(app)) return refuse();
      accept(null);
      return;
    }
    if (path === PATH) {
      if (!ownPageSocket(headers, this.listening)) return refuse();
      this.wss.handleUpgrade(req, socket, head, (ws: WebSocket) =>
        follow(ws, this.o.sockets.page(new SocketTransport(ws))),
      );
      return;
    }
    if (path === APPS_CONNECT) {
      // (step 28) an app Galaxia did not start, connecting: no page's (a browser always says its Origin), to this
      // host as named -- its messages as a panel's socket carries them
      const sockets = this.o.sockets;
      if (!sockets.app || headers.origin || !namedHere(headers.host, this.listening)) return refuse();
      this.wss.handleUpgrade(req, socket, head, (ws) => {
        const c = sockets.app ? sockets.app(new SocketTransport(ws)) : null;
        if (!c) return ws.close(1008);
        follow(ws, c);
      });
      return;
    }
    if (path === "/api/desktop") {
      if (headers.origin || !namedHere(headers.host, this.listening)) return refuse();
      this.wss.handleUpgrade(req, socket, head, (ws) =>
        desktopLink(ws, this.o.home.tokenFile, this.o.native ?? NO_NATIVE_LINK),
      );
      return;
    }
    refuse();
  }

  /** Whether `app`'s panels are agent panes: its manifest's `[panel] slot` is "agent", and it is first party. */
  private agentPane(app: string): boolean {
    const m = this.o.installed.found().apps.get(app);
    return !!m && m.slot === "agent" && this.o.installed.firstParty(m);
  }
}

/** A Host header's name, its port left off (as the panel names this host). */
function hostOf(host: string | undefined): string {
  return (host || "").replace(/:[0-9]*$/, "");
}

/** A request's body, at most `limit` bytes (more: an Error). */
function readBody(req: http.IncomingMessage, limit: number): Promise<Buffer> {
  return new Promise((resolve, reject) => {
    const chunks: Buffer[] = [];
    let size = 0;
    req.on("data", (c: Buffer) => {
      size += c.length;
      if (size > limit) {
        req.removeAllListeners("data");
        req.resume();
        reject(new Error("too large"));
        return;
      }
      chunks.push(c);
    });
    req.on("end", () => resolve(Buffer.concat(chunks)));
    req.on("error", reject);
  });
}

export { HOST, dumps };
