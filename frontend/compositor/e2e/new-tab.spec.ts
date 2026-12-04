// A NEW TAB's page (the Launcher's: apps/launcher, the new_tab slot): "+" on the tabs' bar, or ⌃T (⌘T in the ag app),
// opens a tab showing a message box for a new actor -- Enter starts one where its line says (a group, a folder of one, or
// on its own; a directory; a harness), what was typed its first message, in this tab -- and the apps to open in it
// instead. Where it goes to start with: the place last started in. What is typed is kept with the tab: left with
// something typed, the tab stays, and a task clicked in the list goes in a tab of its own. ⌃W closes the tab shown; the
// only one, emptied, is a new tab again.
import type { Page } from "@playwright/test";
import { appFrame, expect, homeStill, pageHomeRouted, test } from "./test";
import { CLAUDE, CODEX, GATHERER, open } from "./home";
import { launcher, launcherAs, newTabBox } from "./launcher";
import { listFrom, withViews } from "./list-tree";
import { panelRouted } from "./panel-as";
import { side } from "./sidebar";

type Agent = { channel: string; harness?: string; [k: string]: unknown };
type Group = { name: string; agents: Agent[]; [k: string]: unknown };
type Home = Record<string, unknown> & { gatherers: Group[] };
const STARTED = "a1012e00-0000-4000-8000-0000000000e1";
const FOLDER = { id: 7, parent: null, name: "fixes" };
const tabs = (page: Page) => page.locator(".lay-tabs:visible .lay-tab");
const page_ = newTabBox;
const box = (page: Page) => launcher(page).getByRole("textbox", { name: "Message a new actor" });
const chip = (page: Page, which: "in" | "dir" | "on") =>
  launcher(page).locator(`.nt-chip[data-pop="nt:${which}"] .val`);
const chipButton = (page: Page, which: "in" | "dir" | "on") =>
  launcher(page).locator(`.nt-chip[data-pop="nt:${which}"]`);
const row = (page: Page, text: string) => side(page).locator("#agents .agent", { hasText: text });
const menuItem = (page: Page, text: string) =>
  launcher(page)
    .locator(".row-menu[role=menu] [role=menuitem]")
    .filter({ has: launcher(page).locator(".nm", { hasText: new RegExp(`^${text}$`) }) });

// The page on a Mac (where ⌃T and ⌃W are the page's); the server's home -- as the page reads it and as the Launcher and
// the list follow it -- with both harnesses running, every actor in /work/demo, a folder "fixes" in demo, on the home's one
// database (`merged`) or not. Once started, the new actor is listed: in demo (filed in its folder), or on its own. Each
// call a start makes, kept (`asked`), and the Launcher's connection as routed (`routed`).
async function newTabHome(page: Page, merged = false) {
  await page.addInitScript(() => Object.defineProperty(Navigator.prototype, "platform", { get: () => "MacIntel" }));
  const state = { started: "", harness: "" };
  const asked: { path: string; body: Record<string, unknown> }[] = [];
  const made = (home: Home): Home => {
    const demo = home.gatherers.find((x: Group) => x.name === GATHERER) as Group;
    for (const a of demo.agents) a.cwd = "/work/demo";
    home.harnesses = ["claude", "codex"];
    const info = home.harness_info as Record<string, Record<string, unknown>>;
    for (const h of home.harnesses as string[]) info[h] = { ...info[h], runs: true };
    withViews(home, {
      folders: { [GATHERER]: { folders: [FOLDER], filed: state.started === "group" ? { [STARTED]: FOLDER.id } : {} } },
    });
    if (state.started) {
      const claude = demo.agents.find((a) => a.harness === "claude")!;
      const gname = state.started === "alone" ? `self:${STARTED}` : GATHERER;
      const fresh = {
        ...claude,
        channel: STARTED,
        harness: state.harness,
        status: "idle",
        last_user_message: null,
        name: null,
        last: null,
        chattable: true,
        session: {
          session_id: STARTED,
          gatherer: gname,
          harness: state.harness,
          status: "idle",
          terminal: false,
          cwd: "/work/demo",
          created_at: "2030-01-01T00:00:00Z",
        },
      };
      if (state.started === "alone") home.gatherers.push({ ...demo, name: gname, alone: true, agents: [fresh] });
      else demo.agents.push(fresh);
    }
    home.merged = merged;
    return home;
  };
  (await pageHomeRouted(page)).change.push((h) => made(h as Home));
  await homeStill(page);
  const list = await panelRouted(page, "sidebar"); // (and as the list follows it: the Sidebar's)
  list.change.push((h) => made(h as Home));
  // (started, filed and its first message sent over the Launcher's own connection: agents.create, tree.move,
  // agents.send)
  const routed = await launcherAs(page, {
    home: (h) => made(h as Home),
    answers: {
      "agents.create": (body) => {
        asked.push({ path: "sessions", body });
        state.started = body.alone ? "alone" : "group";
        state.harness = String(body.harness);
        const gatherer = body.alone ? `self:${STARTED}` : String(body.group);
        return { session_id: STARTED, gatherer, harness: body.harness, cwd: body.cwd };
      },
      "tree.move": (body) => {
        asked.push({ path: "folders", body });
        routed.again(); // (the home as it is now: the actor in its folder)
        list.again();
        return listFrom({ folders: { [GATHERER]: { folders: [FOLDER], filed: { [STARTED]: FOLDER.id } } } }); // (the tree after it)
      },
      "agents.send": (body) => {
        asked.push({ path: "send", body });
        routed.again();
        list.again();
        return { channel: body.channel, queued: false, terminal: false };
      },
    },
  });
  return { asked, routed };
}

test("+ opens a new tab: Enter starts an actor where its line says, what was typed its first message, in this tab", async ({
  page,
}) => {
  const { asked, routed } = await newTabHome(page);
  await open(page);
  await row(page, CLAUDE).click();
  await page.locator(".lay-tab-add").click();
  await expect(tabs(page)).toHaveCount(2);
  await expect(box(page)).toBeFocused();
  await expect(chip(page, "in")).toHaveText(GATHERER); // the actor last shown's group, nothing started yet
  await expect(chip(page, "dir")).toHaveText("/work/demo"); // its latest active actor's
  await expect(chip(page, "on")).toHaveText("Claude Code");
  await expect(launcher(page).locator(".nt-app", { hasText: "Notepad" })).toBeVisible();
  await chipButton(page, "in").click();
  await expect(menuItem(page, "On its own")).toHaveCount(0); // a database per gatherer: no actor on its own
  await menuItem(page, "fixes").click(); // a folder of demo
  await expect(chip(page, "in")).toHaveText(`${GATHERER} › fixes`);
  await chipButton(page, "on").click();
  await menuItem(page, "Codex").click();
  await expect(chip(page, "on")).toHaveText("Codex");
  await box(page).fill("Look at the parser");
  await box(page).press("Enter");
  await expect.poll(() => asked.map((x) => x.path)).toEqual(["sessions", "folders", "send"]);
  expect(asked[0].body).toEqual({ group: GATHERER, cwd: "/work/demo", harness: "codex" });
  expect(asked[1].body).toEqual({ to: `folder:${FOLDER.id}`, items: [STARTED], group: GATHERER });
  expect(asked[2].body).toEqual({ channel: STARTED, text: "Look at the parser", group: GATHERER });
  // the home handed the Launcher as the folder and the message came (`again`): the test's home made from the server's
  // each time, the started actor in it once -- not made again on the one made before, its group's actors no records
  // then to make the server's next change in
  const handed = routed.homes[routed.homes.length - 1] as Home;
  const demo = handed.gatherers.find((g) => g.name === GATHERER)!;
  expect(demo.agents.filter((a) => a.channel === STARTED)).toHaveLength(1);
  await expect(page_(page)).toHaveCount(0); // the tab shows the actor now
  await expect(tabs(page)).toHaveCount(2);
  await expect(tabs(page).nth(1)).toHaveAttribute("aria-selected", "true");
  await page.locator(".lay-tab-add").click(); // the next new tab: where the last one started, on the default harness
  await expect(chip(page, "in")).toHaveText(`${GATHERER} › fixes`);
  await expect(chip(page, "on")).toHaveText("Claude Code"); // (step 25: the home's, as "+ Agent" starts)
  // kept by the page, for every start box of it (layout.set_start), not in the Launcher's own frame's storage
  expect(
    await page.evaluate(() => ["place", "harness"].map((k) => localStorage.getItem(`ag-platform-start-${k}`))),
  ).toEqual([JSON.stringify({ g: GATHERER, folder: FOLDER.id }), null]);
});

test("a new tab starts where the page's start pick says, on the home's default harness -- not a harness kept before", async ({
  page,
}) => {
  await newTabHome(page);
  await page.addInitScript(
    ([g, folder]) => {
      localStorage.setItem("ag-platform-start-place", JSON.stringify({ g, folder })); // (as the list's start keeps it)
      localStorage.setItem("ag-platform-start-harness", JSON.stringify("codex"));
    },
    [GATHERER, FOLDER.id] as const,
  );
  await open(page);
  await page.locator(".lay-tab-add").click();
  await expect(chip(page, "in")).toHaveText(`${GATHERER} › fixes`);
  await expect(chip(page, "on")).toHaveText("Claude Code");
});

test("on the home's one database, a new tab starts an actor on its own, on any harness", async ({ page }) => {
  const { asked } = await newTabHome(page, true);
  await open(page);
  await row(page, CLAUDE).click();
  await page.locator(".lay-tab-add").click();
  await chipButton(page, "in").click();
  await menuItem(page, "On its own").click();
  await expect(chip(page, "in")).toHaveText("On its own");
  await expect(chip(page, "on")).toHaveText("Claude Code");
  await chip(page, "on").click(); // Codex too: its session is kept under the platform's id from its start
  await menuItem(page, "Codex").click();
  await expect(chip(page, "on")).toHaveText("Codex");
  await expect(launcher(page).locator(".nt-app").first()).toBeDisabled(); // apps open in a group
  await box(page).fill("Something of its own");
  await box(page).press("Enter");
  await expect.poll(() => asked.map((x) => x.path)).toEqual(["sessions", "send"]); // filed in no folder
  expect(asked[0].body).toEqual({ group: GATHERER, cwd: "/work/demo", harness: "codex", alone: true });
  await expect(side(page).locator("#agents .gatherer.alone .agent")).toHaveCount(1);
});

test("⌃T opens a new tab, its box in focus; ⌃W closes the tab shown -- the only one emptied, a new tab", async ({
  page,
}) => {
  await newTabHome(page);
  await open(page);
  await row(page, CLAUDE).click();
  await expect(tabs(page)).toHaveCount(1);
  await page.keyboard.press("Control+t");
  await expect(tabs(page)).toHaveCount(2);
  await expect(box(page)).toBeFocused();
  await page.keyboard.press("Control+t"); // a new tab's page shown already: its box, no other
  await expect(tabs(page)).toHaveCount(2);
  await page.keyboard.press("Control+w"); // from its box: the tab closed, Claude's shown
  await expect(tabs(page)).toHaveCount(1);
  await expect(row(page, CLAUDE).locator(".a-main")).toHaveAttribute("aria-current", "true");
  await expect(page_(page)).toHaveCount(0);
  await page.keyboard.press("Control+w"); // the only tab: emptied, Claude kept as it was (open nowhere now)
  await expect(tabs(page)).toHaveCount(1);
  await expect(page_(page)).toHaveCount(1);
  await expect(box(page)).toBeFocused();
  await row(page, CLAUDE).click(); // into the tab showing nothing
  await expect(tabs(page)).toHaveCount(1);
  await expect(page_(page)).toHaveCount(0);
});

test("what a new tab's box holds is kept with it: a task clicked goes in a tab of its own, and the tab stays", async ({
  page,
}) => {
  await newTabHome(page);
  await open(page);
  await row(page, CLAUDE).click();
  await page.locator(".lay-tab-add").click();
  await box(page).fill("half a thought");
  await row(page, CODEX).click(); // open nowhere: a tab of its own, not this one
  await expect(tabs(page)).toHaveCount(3);
  await expect(tabs(page).nth(2)).toHaveAttribute("aria-selected", "true");
  await expect(tabs(page).nth(1)).toContainText("New tab");
  await tabs(page).nth(1).click();
  await expect(box(page)).toHaveValue("half a thought");
  await page.reload(); // kept in this browser, with the tabs
  await expect(side(page).locator("#agents")).toContainText(GATHERER);
  await expect(box(page)).toHaveValue("half a thought");
});

test("a new tab's app opens in it, in the group its line says", async ({ page }) => {
  await newTabHome(page);
  await open(page);
  await row(page, CLAUDE).click();
  await page.locator(".lay-tab-add").click();
  await launcher(page).locator(".nt-app", { hasText: "Notepad" }).click();
  const pane = page.locator("#top-row > .app-pane[data-app=notepad]");
  await expect(pane).toHaveCount(1);
  await expect(page_(page)).toHaveCount(0);
  await expect(tabs(page)).toHaveCount(2); // in this tab
  await expect(tabs(page).nth(1)).toHaveAttribute("aria-selected", "true");
});

test("a new tab's page is one frame, never loaded again: the same after Settings' page has had its box", async ({
  page,
}) => {
  await newTabHome(page);
  await open(page);
  await page.locator(".lay-tab-add").click();
  await expect(box(page)).toBeFocused();
  const frame = appFrame(page, "launcher")!;
  await frame.evaluate(() => Object.assign(window, { kept: "the same document" }));
  await launcher(page).locator(".nt-app.manage").click(); // the apps installed: Settings' Apps, in this tab
  await expect(page.locator(".work > .lay-empty.st:not([hidden]) > .settings-pane:not([hidden])")).toBeVisible();
  await expect(page.locator(".work > .lay-empty > .app-pane[data-app=launcher]")).toBeHidden(); // kept in its box
  await page.locator(".lay-tab-add").click();
  await expect(box(page)).toBeFocused();
  expect(await frame.evaluate(() => (window as unknown as { kept?: string }).kept)).toBe("the same document");
});
