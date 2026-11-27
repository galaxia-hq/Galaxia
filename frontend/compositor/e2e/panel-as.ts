// An app's panel's own connection to Galaxia (its WebSocket, /_galaxia/ws on the app's own origin) routed through a
// browser test -- the home it follows (home.watch) changed on its way as a test's `home` makes it, and the calls the
// test names (agents.create, agents.send, ...) answered here, each kept; the rest passed on. The Launcher's (launcher.ts)
// and the Sidebar's (sidebar.ts). The home followed is kept here as the server sends it, its changes made into it as
// every follower makes them (applyHomePatch): those of another base, or that don't fit it, passed on as they came and
// the home let go of -- the panel's own follower asks for the whole home again where they don't fit its own, as for
// any follower.
import type { Page, WebSocketRoute } from "@playwright/test";
import { applyHomePatch, PatchError } from "../src/core/api/home-patch";
import type { HomeChange } from "../src/core/api/types";
import { appOrigin, PASS, Refusal } from "./test";

type Args = Record<string, unknown>;
type Home = Record<string, unknown>;
/** A stream's home as the server sent it, and its version. */
type Held = { home: Home; v: unknown };

export interface PanelRouted {
  /** each call answered here, in order */
  calls: { call: string; args: Args }[];
  /** the latest home the dashboard sent sent again, as `home` makes it now */
  again(): void;
  /** each home handed the panel, as `home` made it, latest last */
  homes: Home[];
}

/** App `app`'s panel's connection routed (set before the page opens): the home it follows passed through `home`, the
 * calls named in `answers` answered by them -- fn(args) -> the value (PASS: passed on after all, kept still); thrown (a
 * Refusal: by its kind), refused. */
export async function panelAs(
  page: Page,
  app: string,
  opts: { home?: (home: Home) => Home; answers?: Record<string, (args: Args) => unknown> },
): Promise<PanelRouted> {
  // (each home a copy to `home`: a test's `home` changes what it is given, which the server's must not be)
  const hand = (id: number, held: Held) => {
    const home = (opts.home || ((h) => h))(structuredClone(held.home));
    r.homes.push(home);
    r.socket?.send(JSON.stringify({ stream: id, item: { home, v: held.v } }));
  };
  const r: PanelRouted & { socket: WebSocketRoute | null; watches: Map<number, Held | null> } = {
    calls: [],
    homes: [],
    socket: null,
    watches: new Map(),
    again: () => {
      for (const [id, held] of r.watches) if (held) hand(id, held);
    },
  };
  const host = new URL(appOrigin(app)).host; // (its origin http://, its connection ws://)
  await page.routeWebSocket(
    (url) => url.host === host && url.pathname === "/_galaxia/ws",
    (ws) => {
      const server = ws.connectToServer();
      r.socket = ws;
      r.watches.clear();
      ws.onMessage((m) => {
        const c = typeof m === "string" ? (JSON.parse(m) as { id?: number; call?: string; args?: Args }) : null;
        const answer = c?.call ? opts.answers?.[c.call] : undefined;
        if (c && c.id !== undefined && c.call && answer) {
          const args = c.args || {};
          r.calls.push({ call: c.call, args });
          try {
            const value = answer(args);
            if (value === PASS) return server.send(m);
            ws.send(JSON.stringify({ reply: c.id, value: value ?? null }));
          } catch (e) {
            const kind = e instanceof Refusal ? e.kind : "refused";
            ws.send(JSON.stringify({ reply: c.id, error: kind, message: String((e as Error).message || e) }));
          }
          return;
        }
        if (c && c.id !== undefined && c.call === "home.watch") r.watches.set(c.id, null);
        server.send(m);
      });
      server.onMessage((m) => {
        const got =
          typeof m === "string" ? (JSON.parse(m) as { stream?: unknown; item?: Record<string, unknown> }) : null;
        const id = typeof got?.stream === "number" ? got.stream : null;
        if (id !== null && r.watches.has(id) && got?.item && opts.home) {
          const it = got.item as { home?: Home; changes?: HomeChange[]; v?: unknown; base?: unknown };
          const had = r.watches.get(id);
          let home = it.home ?? null;
          if (!home && had && Array.isArray(it.changes) && it.base === had.v)
            try {
              home = applyHomePatch(had.home, it.changes);
            } catch (e) {
              if (!(e instanceof PatchError)) throw e;
            }
          if (!home) {
            // not of the home held: passed on as it came, the home let go of (module doc)
            r.watches.set(id, null);
            ws.send(m);
            return;
          }
          const held = { home, v: it.v };
          r.watches.set(id, held);
          hand(id, held);
          return;
        }
        ws.send(m);
      });
    },
  );
  return r;
}
