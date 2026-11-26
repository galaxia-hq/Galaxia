// What the browser tests share: Galaxia's Playwright helpers, shipped with it for apps' tests too (application_layer/testing/
// e2e/test.ts: `test` with its checks, the apps' origins, a panel's faked connection, an app's panel's menu, the engines'
// skips...), and, the dashboard's own tests' alone, the page's streams changed on their way (chatAs, homeAs).
import type { Page, WebSocketRoute } from "@playwright/test";
import { applyHomePatch } from "../src/core/api/home-patch";
import type { HomePatch } from "../src/core/api/types";

export * from "../../../application_layer/testing/e2e/test";

/** The page's streams as the server sends them, each `chat` (what Chat shows of the actor: chat_view.py's view) passed
 * through `change` on its way; `again()` sends the latest again, changed as `change` changes it now. */
export async function chatAs(page: Page, change: (view: Record<string, unknown>) => Record<string, unknown>) {
  let last: [string, Record<string, unknown>] | null = null;
  let socket: WebSocketRoute | null = null;
  await page.routeWebSocket(/\/api\/ws$/, (ws) => {
    socket = ws;
    const server = ws.connectToServer();
    server.onMessage((m) => {
      const [id, name, ...data] = typeof m === "string" ? m.split("\n") : [];
      if (name !== "chat") return ws.send(m);
      last = [id, JSON.parse(data.join("\n"))];
      ws.send(`${id}\nchat\n${JSON.stringify(change(last[1]))}`);
    });
  });
  return {
    again: () => {
      if (socket && last) socket.send(`${last[0]}\nchat\n${JSON.stringify(change(last[1]))}`);
    },
  };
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

/** The page's homes as the server sends them, each passed through `change` -- its patches made into the home, and the
 * home sent whole -- `again()` sends the latest again, changed as `change` changes it now -- once the stream has sent
 * one (`sent()`): the page's first home comes from /api/home, and the stream sends one only when the home changes. */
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
  return {
    again: () => {
      for (const [id, h] of last) socket?.send(`${id}\nhome\n${JSON.stringify(change(structuredClone(h)))}`);
    },
    sent: () => last.size > 0,
  };
}

/** The page's own connection (/_galaxia/ws: its `galaxia`, core/api/galaxia.ts) passed through to the server, but each
 * call `answers` names (as the definition does: "agents.interrupt") answered here -- fn(args) -> its value -- its args
 * kept, in order (`made(call)`). */
export async function galaxiaAs(page: Page, answers: Record<string, (args: Record<string, unknown>) => unknown>) {
  const made: Record<string, Record<string, unknown>[]> = {};
  await page.routeWebSocket(/\/_galaxia\/ws$/, (ws) => {
    const server = ws.connectToServer();
    ws.onMessage((m) => {
      let call: { id?: number; call?: string; args?: Record<string, unknown>; bytes?: number } | null = null;
      try {
        call = typeof m === "string" ? JSON.parse(m) : null;
      } catch {
        /* not the protocol's */
      }
      // (a call with bytes after it is the server's: its frame goes on after it)
      if (call && call.id !== undefined && call.call && call.call in answers && !call.bytes) {
        (made[call.call] ||= []).push(call.args || {});
        ws.send(JSON.stringify({ reply: call.id, value: answers[call.call](call.args || {}) ?? null }));
        return;
      }
      server.send(m);
    });
    server.onMessage((m) => ws.send(m));
  });
  return { made: (call: string) => made[call] || [] };
}
