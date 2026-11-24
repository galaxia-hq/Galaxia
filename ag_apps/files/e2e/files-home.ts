// What the Files app's browser tests share: a project to open -- a git repository the test makes, with a script that
// draws an SVG -- a file opened as an agent's link to it opens it (`ag://files/file/<path>`, drawn as Chat draws a
// message and clicked), an intent raised from the Files panel itself (as a page's link raises one), the app's pane and
// panel, and the calls its panel makes over its own connection to Galaxia held by the test (`holdCalls`: what would
// start an actor, or message one, which the test home's actors have no terminal for).
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import type { Page } from "@playwright/test";
import { appFrame, expect } from "./galaxia/test";

export const filesPane = (page: Page) => page.locator("#top-row > .app-pane[data-app=files]");
export const filesPanel = (page: Page) => filesPane(page).frameLocator("iframe");

export function project(): { repo: string; plot: string } {
  const repo = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "galaxia-files-")));
  const plot = path.join(repo, "plot.py");
  fs.writeFileSync(
    plot,
    'print(\'drawing\')\nopen(\'out.svg\', \'w\').write(\'<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40"><rect width="40" height="40" fill="#3a7"/></svg>\')\n',
  );
  const env = {
    ...process.env,
    GIT_AUTHOR_NAME: "t",
    GIT_AUTHOR_EMAIL: "t@t",
    GIT_COMMITTER_NAME: "t",
    GIT_COMMITTER_EMAIL: "t@t",
  };
  execFileSync("git", ["init", "-q"], { cwd: repo, env });
  execFileSync("git", ["add", "."], { cwd: repo, env });
  execFileSync("git", ["commit", "-qm", "init"], { cwd: repo, env });
  return { repo, plot };
}

/** A message's words in the actor's pane, drawn as Chat draws them (the page's markdown): its first link. */
export async function says(page: Page, id: string, md: string) {
  await page.locator("#pane-here").evaluate(
    (here, [id, text]) => {
      const ag = (window as unknown as { agPage: { ui: { markdown: (t: string) => HTMLElement } } }).agPage;
      const box = ag.ui.markdown(text);
      box.id = id;
      Object.assign(box.style, { position: "absolute", left: "40px", top: "60px", zIndex: "50" });
      here.append(box);
    },
    [id, md],
  );
  return page.locator(`#${id} a`).first();
}

let links = 0;
const folderOf = new WeakMap<Page, string>(); // the folder a Files app the page opens with none named is opened on
/** The file opened in the Files app as an agent's link to it opens it: the Files app open takes it, else a new one --
 * on the file's folder: the test home's actors work in a folder that is not there (a link of theirs names none), so
 * the page's open of one is given the file's. */
export async function openFile(page: Page, file: string) {
  if (!folderOf.has(page))
    await page.route("**/api/apps/open", async (route) => {
      const b = route.request().postDataJSON() as { folder?: string | null };
      await route.continue({ postData: JSON.stringify({ ...b, folder: b.folder || folderOf.get(page) }) });
    });
  folderOf.set(page, path.dirname(file));
  const link = await says(page, `said-${++links}`, `[${path.basename(file)}](ag://files/file${file})`);
  await link.click();
  await expect(filesPane(page)).toHaveCount(1);
  await expect(filesPanel(page).locator(".ed-head .ed-path")).toContainText(path.basename(file));
  await expect(filesPanel(page).locator(".cm-content")).toHaveCount(1);
  await page.locator(`#said-${links}`).evaluate((n) => n.remove());
}

/** An intent raised from the Files panel, as a page's link raises it (galaxia.ui.intent): the app that takes it does. */
export async function raise(page: Page, kind: string, data: Record<string, unknown>) {
  type Panel = { editor: { ui: { intent: (k: string, o: { data: object }) => Promise<unknown> } } };
  await appFrame(page, "files")!.evaluate(
    ([k, d]) => (window as unknown as Panel).editor.ui.intent(k as string, { data: d as object }),
    [kind, data],
  );
}

/** A call the panel made over its own connection, held: its name and its arguments. */
export type HeldCall = { call: string; args: Record<string, unknown> };
/** The calls named in `held` its panel makes over its own connection to Galaxia (/_galaxia/ws), answered by the test --
 * each with what its function returns -- the rest passed on to the dashboard; and the answers to those named in
 * `replies` changed by them on their way back. Before the panel opens. -> the calls held, as they come. */
export async function holdCalls(
  page: Page,
  held: Record<string, (args: Record<string, unknown>) => unknown>,
  replies: Record<string, (value: unknown) => unknown> = {},
): Promise<HeldCall[]> {
  const calls: HeldCall[] = [];
  await page.routeWebSocket(/\/_galaxia\/ws\?/, (ws) => {
    const server = ws.connectToServer();
    const asked = new Map<number, string>(); // a call whose answer is changed: its id -> its name
    ws.onMessage((raw) => {
      if (typeof raw === "string") {
        let m: { id?: number; call?: string; args?: Record<string, unknown> } | null = null;
        try {
          m = JSON.parse(raw);
        } catch {
          m = null;
        }
        if (m && m.call && m.id !== undefined && held[m.call]) {
          calls.push({ call: m.call, args: m.args || {} });
          const value = held[m.call](m.args || {});
          ws.send(JSON.stringify({ reply: m.id, value: value === undefined ? null : value }));
          return;
        }
        if (m && m.call && m.id !== undefined && replies[m.call]) asked.set(m.id, m.call);
      }
      server.send(raw);
    });
    server.onMessage((raw) => {
      if (typeof raw === "string" && asked.size) {
        let m: { reply?: number; value?: unknown; error?: string; bytes?: number } | null = null;
        try {
          m = JSON.parse(raw);
        } catch {
          m = null;
        }
        if (m && m.reply !== undefined && asked.has(m.reply) && !m.error && !m.bytes) {
          const name = asked.get(m.reply)!;
          asked.delete(m.reply);
          ws.send(JSON.stringify({ ...m, value: replies[name](m.value) }));
          return;
        }
      }
      ws.send(raw);
    });
  });
  return calls;
}
