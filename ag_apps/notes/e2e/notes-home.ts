// What the Notes tests share: the Notes panel opened from the gatherer's menu, a page made and binned in it, its tools
// called as an agent calls them, its backend's routes asked from within it, and what it sends the actors held.
import type { FrameLocator, Locator, Page } from "@playwright/test";
import { expect } from "./galaxia/test";
import { GATHERER } from "./galaxia/home";

/** The test home's actors' channels (application_layer/testing/home.py's ACTORS): the Claude Code one, named CLAUDE,
 * and the Codex one. */
export const CLAUDE_CH = "5f0c2a2e-8d1b-4c7e-9a3f-1b2c3d4e5f60";
export const CODEX_CH = "019a1f2b-3c4d-7e5f-8a9b-0c1d2e3f4a5b";

type Said = Record<string, unknown> & { channel?: string; text?: string };
/** What the panel sends the actors, held and kept: each galaxia.agents.send ({channel, text}) and galaxia.agents.answer
 * ({channel, call, choice}) it makes over its own connection to the dashboard (its WebSocket, /_galaxia/ws), answered as
 * the dashboard answers them -- a message {channel} -- and the rest of what goes over it passed through. The test
 * home's actors have no terminal to type into. `refuse`: each message refused so instead, as one an actor's terminal
 * can't take now is. Set before the panel opens. */
export async function holdMessages(page: Page, refuse = ""): Promise<{ sent: Said[]; answered: Said[] }> {
  const sent: Said[] = [],
    answered: Said[] = [];
  await page.routeWebSocket(/\/_galaxia\/ws\?/, (ws) => {
    const server = ws.connectToServer();
    ws.onMessage((m) => {
      let msg: { id?: number; call?: string; args?: Said } | null = null;
      if (typeof m === "string")
        try {
          msg = JSON.parse(m);
        } catch {
          msg = null;
        }
      const args = (msg && msg.args) || {};
      if (msg && msg.call === "agents.send") {
        if (refuse) return ws.send(JSON.stringify({ reply: msg.id, error: "refused", message: refuse }));
        sent.push(args);
        return ws.send(JSON.stringify({ reply: msg.id, value: { channel: args.channel } }));
      }
      if (msg && msg.call === "agents.answer") {
        answered.push(args);
        return ws.send(JSON.stringify({ reply: msg.id, value: null }));
      }
      server.send(m);
    });
    server.onMessage((m) => ws.send(m));
  });
  return { sent, answered };
}

/** A route of the panel's backend asked from within the panel, as its own code asks it (its origin, its instance in
 * the query): its answer's JSON; a status of 400 or more, an error. */
export async function panelApi(panel: FrameLocator, path: string, body?: unknown): Promise<Record<string, unknown>> {
  return panel.locator("body").evaluate(
    async (_, [path, body]) => {
      type Kit = { Galaxia: { connect(): Promise<{ instance: { group: string; id: string } }> } };
      const g = await (window as unknown as Kit).Galaxia.connect();
      const q = new URLSearchParams({ gatherer: g.instance.group, instance: g.instance.id });
      const init =
        body === undefined
          ? undefined
          : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
      const r = await fetch(`/api/${path}?${q}`, init);
      if (!r.ok) throw new Error(await r.text());
      return r.json();
    },
    [path, body] as const,
  );
}

export async function openNotes(page: Page): Promise<{ panel: FrameLocator; instance: string }> {
  const row = page.locator("#agents .gatherer-row").first();
  await row.hover(); // its buttons shown while hovered
  await row.locator("button.new-more").click();
  const entry = page.locator(".row-menu[role=menu] button", { has: page.getByText("Notes", { exact: true }) });
  await expect(entry.locator("img.app-mark")).toHaveCount(1); // the app's own mark in the menu
  await entry.click();
  const pane = page.locator("#top-row > .app-pane[data-app=notes]");
  await expect(pane).toHaveCount(1);
  const panel = pane.frameLocator("iframe");
  await expect(panel.locator("body[data-ready='1']")).toHaveCount(1);
  const src = (await pane.locator("iframe").getAttribute("src")) || "";
  return { panel, instance: new URL(src).searchParams.get("instance") || "" };
}

/** A tool of the app's called as an agent calls it: its text, and whether it is an error. */
export async function call(page: Page, instance: string, tool: string, args: Record<string, unknown>) {
  const got = await (
    await page.request.post("/api/apps/call", { data: { app: "notes", gatherer: GATHERER, instance, tool, args } })
  ).json();
  return { text: got.content[0].text as string, error: got.isError as boolean };
}

/** Whether the caret is in this line's words (`.tx`, a caption's too): the page's lines are one editor (its root,
 * #blocks, has the focus whichever line the caret is in), its selection in the line, and the editor taking keys. */
export const caretIn = (words: Locator) =>
  words.evaluate((tx) => {
    const root = tx.closest("#blocks") as HTMLElement | null,
      s = getSelection();
    return (
      !!root &&
      document.activeElement === root &&
      root.isContentEditable &&
      !!s?.anchorNode &&
      tx.contains(s.anchorNode)
    );
  });

export async function newPage(page: Page, panel: FrameLocator, title: string) {
  await panel.locator("#new-page").click();
  await expect(panel.locator("#title")).toBeFocused();
  await page.keyboard.type(title);
  await page.keyboard.press("Enter");
}

/** The page, put in the trash from its row's menu, then deleted for good from the trash, and saved. By its title
 * exactly: "Undo" is not "Undone", a page another test left. Every page of that title goes: an attempt of the same
 * test that failed earlier in this home (a retry) may have left its own. */
export async function binPage(panel: FrameLocator, title: string) {
  const exact = title.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const rows = panel.locator(".pg-row").filter({ has: panel.locator(".nm", { hasText: new RegExp(`^${exact}$`) }) });
  const binned = panel
    .locator(".trash-row")
    .filter({ has: panel.locator(".nm", { hasText: new RegExp(`(^|\\s)${exact}$`) }) });
  await expect(rows).not.toHaveCount(0);
  for (let n = await rows.count(); n > 0; n--) {
    const row = rows.first();
    await row.hover();
    await row.locator(".acts button[title=More]").click();
    await panel.locator(".pop .it", { hasText: "Move to trash" }).click();
    await expect(rows).toHaveCount(n - 1);
  }
  await panel.locator("#trash-btn").click();
  await expect(binned).not.toHaveCount(0);
  for (let n = await binned.count(); n > 0; n--) {
    await binned.first().locator("button[title='Delete for good']").click();
    await expect(binned).toHaveCount(n - 1);
  }
  await panel.locator("#trash-btn").click();
  // sent before the test goes on, or ends: a change made while one is still being sent waits for it, and one sent as the
  // page closes may land after the next test of that title has looked in the trash
  await expect(panel.locator("#saved")).toHaveText("Saved");
}
