// The Terminal view over the page's own connection (its `galaxia`: features/terminal/term.ts): an actor whose terminal
// the dashboard runs, its view listening through agents.terminal -- what it printed drawn -- and each key typed in it
// going out as agents.type, its bytes after it, as typed. The page's connection is played by the test (no terminal
// runs on the test home): its hello, the stream's items with their bytes, each call recorded.
import type { Page, WebSocketRoute } from "@playwright/test";
import { expect, homeAs, test } from "./test";
import { CLAUDE, openActor } from "./home";

const CLAUDE_CHANNEL = "5f0c2a2e-8d1b-4c7e-9a3f-1b2c3d4e5f60";

/** The page's connection, played: each call recorded ({call, args}, bytes in place), agents.terminal answered with
 * `printed`, any other call with null. */
async function playGalaxia(page: Page, printed: string) {
  const calls: { call: string; args: Record<string, unknown> }[] = [];
  await page.routeWebSocket(/\/_galaxia\/ws$/, (ws: WebSocketRoute) => {
    let held: { id: number; call: string; args: Record<string, unknown> } | null = null;
    const answer = (m: { id: number; call: string; args: Record<string, unknown> }) => {
      calls.push({ call: m.call, args: m.args });
      if (m.call !== "agents.terminal") return ws.send(JSON.stringify({ reply: m.id, value: null }));
      const data = Buffer.from(printed);
      ws.send(JSON.stringify({ reply: m.id, stream: true }));
      ws.send(
        JSON.stringify({
          stream: m.id,
          item: { data: { $bytes: [0, data.length] }, at: data.length, reset: true },
          bytes: data.length,
        }),
      );
      ws.send(data);
    };
    ws.onMessage((raw) => {
      if (typeof raw !== "string") {
        // a call's bytes, after it: each {"$bytes": [at, n]} of its args those bytes
        if (!held) return;
        const m = held;
        held = null;
        const args = Object.fromEntries(
          Object.entries(m.args).map(([k, v]) => {
            const at = (v as { $bytes?: [number, number] } | null)?.$bytes;
            return [k, at ? raw.subarray(at[0], at[0] + at[1]).toString("utf8") : v];
          }),
        );
        return answer({ ...m, args });
      }
      const m = JSON.parse(raw);
      if (m.hello) return ws.send(JSON.stringify({ hello: { protocol: m.hello.protocol, calls: [], conn: "page-1" } }));
      if (m.id === undefined || !m.call) return;
      if (m.bytes) held = m;
      else answer(m);
    });
  });
  return calls;
}

test("the Terminal view listens through agents.terminal and types through agents.type", async ({ page }) => {
  const homes = await homeAs(page, (home) => {
    for (const g of home.gatherers as { agents: Record<string, unknown>[] }[])
      for (const a of g.agents)
        if (a.channel === CLAUDE_CHANNEL)
          Object.assign(a, {
            session: { ...((a.session as object) || {}), session_id: CLAUDE_CHANNEL, terminal: true, status: "idle" },
            running: true,
            chattable: true,
          });
    return home;
  });
  // (played after homeAs routes the page's connection: the last route of it the one it takes)
  const calls = await playGalaxia(page, "hello from the terminal\r\n");
  await openActor(page, CLAUDE);
  await expect.poll(() => homes.sent()).toBe(true);
  homes.again();
  await page.locator("#controls").getByRole("button", { name: "Terminal" }).click();
  await expect
    .poll(() => calls.find((c) => c.call === "agents.terminal")?.args)
    .toEqual({
      channel: CLAUDE_CHANNEL,
      cols: 0, // its xterm not drawn yet: its size left as it is, then resized once it is fitted
      rows: 0,
    });
  await expect(page.locator("#main .xterm-cover")).toHaveCount(0); // it runs: nothing over it
  await page.locator("#main .xterm-host").click();
  await page.keyboard.type("hi");
  await expect
    .poll(() =>
      calls
        .filter((c) => c.call === "agents.type")
        .map((c) => c.args.data)
        .join(""),
    )
    .toBe("hi");
  expect(calls.filter((c) => c.call === "agents.type").every((c) => c.args.channel === CLAUDE_CHANNEL)).toBe(true);
});
