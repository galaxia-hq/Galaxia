// The Launcher (apps/launcher: a new tab's page, the screen's new_tab slot) as the browser tests drive it: its frame in
// the work area's box for a tab showing nothing, and its own connection to Galaxia (its panel's WebSocket,
// /_galaxia/ws on its own origin) routed through the test -- the home it follows (home.watch) changed on its way as a
// test's `home` makes it, and the calls the test names (agents.create, agents.send, ...) answered here, each kept; the
// rest passed on.
import type { FrameLocator, Locator, Page, WebSocketRoute } from "@playwright/test";
import { applyHomePatch } from "../src/core/api/home-patch";
import type { HomeChange } from "../src/core/api/types";
import { appOrigin, Refusal } from "./test";

type Args = Record<string, unknown>;
type Home = Record<string, unknown>;

/** The box for a tab showing nothing, showing the Launcher's frame. */
export const newTabBox = (page: Page): Locator =>
  page.locator(".work > .lay-empty.slotted:not([hidden]) > .app-pane[data-app=launcher]:not([hidden])");
/** The Launcher's page, in its frame. */
export const launcher = (page: Page): FrameLocator => newTabBox(page).frameLocator("iframe.app-frame");

export interface LauncherRouted {
  /** each call answered here, in order */
  calls: { call: string; args: Args }[];
  /** the latest home the dashboard sent sent again, as `home` makes it now */
  again(): void;
}

/** The Launcher's connection routed (set before the page opens): the home it follows passed through `home`, the calls
 * named in `answers` answered by them -- fn(args) -> the value; thrown (a Refusal: by its kind), refused. */
export async function launcherAs(
  page: Page,
  opts: { home?: (home: Home) => Home; answers?: Record<string, (args: Args) => unknown> },
): Promise<LauncherRouted> {
  const r: LauncherRouted & { socket: WebSocketRoute | null; watches: Map<number, Home | null> } = {
    calls: [],
    socket: null,
    watches: new Map(),
    again: () => {
      for (const [id, home] of r.watches)
        if (home) r.socket?.send(JSON.stringify({ stream: id, item: { home: (opts.home || ((h) => h))(home) } }));
    },
  };
  const host = new URL(appOrigin("launcher")).host; // (its origin http://, its connection ws://)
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
            ws.send(JSON.stringify({ reply: c.id, value: answer(args) ?? null }));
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
          const it = got.item as { home?: Home; changes?: HomeChange[]; v?: unknown };
          const had = r.watches.get(id);
          const home = it.home ?? (had && it.changes ? { ...applyHomePatch(had, it.changes), v: it.v } : null);
          if (!home) return; // (a change before any home)
          r.watches.set(id, home);
          ws.send(JSON.stringify({ stream: id, item: { home: opts.home(structuredClone(home)), v: it.v } }));
          return;
        }
        ws.send(m);
      });
    },
  );
  return r;
}
