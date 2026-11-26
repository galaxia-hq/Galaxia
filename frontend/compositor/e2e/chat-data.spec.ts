// Chat's data (apps/chat's chat/data.ts, files.ts): the turns as its stream's view has them (agents.view, on its panel's
// connection), and a turn's files fetched beside them (agents.files) only when that view says the turns moved on -- not
// again at each home the page's stream sends.
import type { Page, WebSocketRoute } from "@playwright/test";
import { chat, chatAs, expect, galaxiaAs, galaxiaRouted, homeSent, test } from "./test";
import { CLAUDE, openActor } from "./home";

/** The page's stream as the server sends it, each `home` (its patches made into it) kept so `again(change)` sends the
 * latest again, changed. */
async function homesAs(page: Page) {
  let last: [string, Record<string, unknown>] | null = null;
  let socket: WebSocketRoute | null = null;
  await page.routeWebSocket(/\/api\/ws$/, (ws) => {
    socket = ws;
    const server = ws.connectToServer();
    server.onMessage((m) => {
      const [id, name, ...data] = typeof m === "string" ? m.split("\n") : [];
      const home = homeSent(last?.[1], name, data.join("\n"));
      if (home) last = [id, home];
      ws.send(m);
    });
  });
  return {
    has: () => last !== null,
    again: (change: (v: Record<string, unknown>) => Record<string, unknown>) => {
      if (socket && last) socket.send(`${last[0]}\nhome\n${JSON.stringify(change(structuredClone(last[1])))}`);
    },
  };
}

test("fetches a turn's files once, and again only when the stream's view says the turns moved on", async ({ page }) => {
  const calls = await galaxiaAs(page, {});
  const asked = () => calls.made("agents.files").length;
  let answered = 0; // the turn's files fetched and come back: each its answer
  (await galaxiaRouted(page)).replies.push((call, _args, value) => {
    if (call === "agents.files") answered++;
    return value;
  });
  // the view as the stream sends it -- its latest turn gone on by `on`
  let on = 0,
    seen = false;
  const sent = await chatAs(page, (v) => {
    seen = true;
    const turns = v.turns as { end?: number | null; calls?: number }[];
    const t = turns[turns.length - 1];
    if (on && t) t.end = (t.end ?? 0) + on;
    return v;
  });
  const homes = await homesAs(page);
  await openActor(page, CLAUDE);
  await expect(chat(page).locator("#main .fl-turn.on .fl-finished .now")).toHaveText("Done");
  await expect.poll(() => homes.has() && seen).toBe(true);
  await expect.poll(() => asked() > 0 && answered === asked()).toBe(true); // the actor's own loads over: each answered
  const before = asked();
  // homes, as the stream sends one for any change anywhere: drawn, nothing fetched
  for (const n of [1, 2, 3]) homes.again((h) => ({ ...h, now: (h.now as number) + n }));
  await page.waitForTimeout(1000);
  expect(asked()).toBe(before);
  // the view the same but for its latest turn, gone on: its files fetched again, once
  on = 1;
  sent.again();
  await expect.poll(asked).toBe(before + 1);
  await page.waitForTimeout(500);
  expect(asked()).toBe(before + 1);
});
