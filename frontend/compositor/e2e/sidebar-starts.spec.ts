// The Sidebar's start pieces (step 11: the list the Sidebar's where the page asks, `?sidebar`): a group's and a folder's
// "+" -- its menu a popup of the Sidebar's, "Agent" starting one there, two drop-downs on its line picking its harness
// (the home's default first) and its machine (This Mac first; step 25), an app's "…" opening its box in the menu's place
// -- the hover card's "+ actor" (its drop-down and its box hung where the card was), the list head's "+" for an actor on
// its own, and the list's form for a new actor where no directory is known. What starts is shown as a click on its row
// shows it, its message box given the keys, and where it started kept as the page's start pick, which the next new tab
// starts from (on the home's default harness).
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import type { Page } from "@playwright/test";
import { newFolder, noFolders, treeOf } from "./folder-tree";
import { CLAUDE, GATHERER } from "./home";
import { launcher, launcherAs } from "./launcher";
import {
  openSidebar,
  popupPage,
  side,
  sideBox,
  sideCard,
  sideMenu,
  sidePopup,
  sideRows,
  sidebarAs,
  sidebarHeld,
  SIDE,
} from "./sidebar";
import { appOrigin, chat, closePanel, expect, homeAs, oneProcess, panelMenu, PASS, Refusal, test } from "./test";

oneProcess(); // (Esc in a popup of the Sidebar's, which closes it: e2e/test.ts)

type Home = Record<string, unknown>;
type Actor = Record<string, unknown> & { channel: string; harness?: string };
type Group = { name: string; alone?: boolean; agents: Actor[] };

const CLAUDE_CHANNEL = "5f0c2a2e-8d1b-4c7e-9a3f-1b2c3d4e5f60";
/** What the home read calls this machine where the test's platform runs: "This Mac" on a Mac, else its host name
 * (the platform's machines/' ownLabel), so this passes on a Linux runner as on the user's Mac. */
const THIS_MACHINE = process.platform === "darwin" ? "This Mac" : os.hostname();

/** A home with both harnesses running here (`hs`), every actor of the test's group working in `cwd` (null: none
 * known) -- as the Sidebar and the Launcher follow it. */
function startable(cwd: string | null, hs = ["claude", "codex"], also: (home: Home) => void = () => {}) {
  return (home: Home): Home => {
    const demo = (home.gatherers as Group[]).find((g) => g.name === GATHERER)!;
    for (const a of demo.agents) {
      a.cwd = cwd;
      if (!cwd && a.session) (a.session as Record<string, unknown>).cwd = null;
    }
    home.harnesses = hs;
    const info = home.harness_info as Record<string, Record<string, unknown>>;
    for (const h of hs) info[h] = { ...info[h], runs: true };
    also(home);
    return home;
  };
}
/** The Sidebar's popup open, once it is placed and grown in: its box. */
async function settled(page: Page) {
  await expect(sidePopup(page)).not.toHaveClass(/placing/);
  await page.waitForTimeout(200);
  return (await sidePopup(page).boundingBox())!;
}
type Box = { x: number; y: number; width: number; height: number };
/** Whether two popups hang from the same place: their left edges, and their tops (both below it) or their bottoms
 * (both above it). */
const hungAlike = (a: Box, b: Box) =>
  Math.abs(a.x - b.x) < 2 && (Math.abs(a.y - b.y) < 2 || Math.abs(a.y + a.height - (b.y + b.height)) < 2);
const menuItem = (page: Page, text: string) =>
  sideMenu(page)
    .getByRole("menuitem")
    .filter({ has: popupPage(page).locator(".nm", { hasText: new RegExp(`^${text}$`) }) });
/** The drop-down on a new agent's line of a "+" menu: "Harness" or "Machine". */
const pick = (page: Page, name: "Harness" | "Machine") => sideMenu(page).getByRole("combobox", { name, exact: true });
/** A drop-down's options, as said. */
const options = (page: Page, name: "Harness" | "Machine") => pick(page, name).locator("option");
/** A machine of Settings -> Machines, as the home lists it (machines.list's). */
const machine = (name: string, state = "reachable") => ({
  name,
  reach: name === "local" ? [] : ["ssh"],
  home: name === "local" ? "/h" : "~/.galaxia",
  state,
  since: null,
  why: null,
  there: null,
});

test("a folder's + in the Sidebar: its Agent starts one there on the default harness -- filed in it, shown, its box given the keys, where it started the next new tab's", async ({
  page,
  browserName,
}) => {
  // the page's home with Claude's session one that can be messaged here (the actor "started" is it: shown, its box
  // given the keys); the Sidebar's and the Launcher's with both harnesses running, its actors in /work/demo
  const homes = await homeAs(page, (home) => {
    for (const g of home.gatherers as Group[])
      for (const a of g.agents)
        if (a.channel === CLAUDE_CHANNEL)
          Object.assign(a, {
            session: { ...((a.session as object) || {}), session_id: CLAUDE_CHANNEL },
            chattable: true,
          });
    return home;
  });
  const asked: Record<string, unknown>[] = [];
  const filed: Record<string, unknown>[] = [];
  await sidebarAs(page, {
    home: startable("/work/demo"),
    answers: {
      "agents.create": (a) => {
        asked.push(a);
        return { session_id: CLAUDE_CHANNEL, gatherer: GATHERER };
      },
      "tree.move": (a) => {
        filed.push(a);
        return PASS;
      },
    },
  });
  await launcherAs(page, { home: startable("/work/demo") });
  const held = await sidebarHeld(page, ["layout.set_start", "layout.show"]);
  const ideas = await newFolder(page, "Ideas");
  try {
    await openSidebar(page);
    await expect.poll(() => homes.sent()).toBe(true);
    homes.again();
    await sideRows(page).filter({ hasText: CLAUDE }).click(); // (Claude shown, its box one to write in; the keys then
    await expect(chat(page).locator("#composer-text")).toBeEnabled(); // the "+"'s and its menu's)
    const line = side(page).locator("#agents .folder-line", { hasText: "Ideas" });
    await line.hover();
    await line.locator("button.new-actor").click();
    await expect(sideMenu(page).locator(".hd")).toContainText("New in Ideas"); // (its directory under it)
    const frame = (await page.locator(SIDE).boundingBox())!;
    const menu = (await sidePopup(page).boundingBox())!;
    expect(menu.x + menu.width).toBeGreaterThan(frame.x + frame.width); // past the column's edge: a popup, not cut off
    await expect(sideMenu(page).locator("[role=menuitem] .nm").first()).toHaveText("Agent"); // first, then the apps
    // on its line, its harness (the default picked) and its machine (This Mac picked) -- no line of its own for either
    await expect(pick(page, "Harness")).toHaveValue("claude");
    await expect(options(page, "Harness")).toHaveText(["Claude Code", "Codex"]);
    await expect(pick(page, "Machine")).toHaveValue("local");
    await expect(options(page, "Machine")).toHaveText([THIS_MACHINE]);
    await expect(menuItem(page, "on Codex")).toHaveCount(0);
    // its face: the avatar the group's next actor is given (the home's next_avatar), the harness picked at its corner
    const face = menuItem(page, "Agent").locator(".nx img");
    await expect(face).toHaveAttribute("src", /\/avatars\/[a-z0-9_-]+\/[a-z0-9_-]+\.svg$/);
    await expect(menuItem(page, "Agent").locator(".nx .nx-badge svg")).toHaveCount(1);
    await menuItem(page, "Agent").click();
    await expect.poll(() => asked).toEqual([{ group: GATHERER, cwd: "/work/demo", harness: "claude" }]);
    await expect.poll(async () => (await treeOf(page)).filed[CLAUDE_CHANNEL]).toBe(ideas); // filed there once started
    expect(filed).toEqual([{ to: `folder:${ideas}`, items: [CLAUDE_CHANNEL], group: GATHERER }]);
    // where it started kept as the page's start pick; shown as a click on its row shows it, its box given the keys
    await expect.poll(() => held.made("layout.set_start")).toEqual([{ place: { g: GATHERER, folder: ideas } }]);
    await expect
      .poll(async () => (await held.made("layout.show")).at(-1))
      .toEqual({
        group: GATHERER,
        item: CLAUDE_CHANNEL,
        keys: { alt: false, shift: false, ctrl: false, meta: false },
        view: "files",
        focus: true,
      });
    await expect(sideRows(page).filter({ hasText: CLAUDE }).locator(".a-main")).toHaveAttribute("aria-current", "true");
    // the page gives Chat's frame the keys -- its box takes them (Firefox and WebKit, driven, leave the keys in the frame
    // that had them: the page's own starts' focusBox the same)
    await expect.poll(() => page.evaluate(() => document.activeElement?.closest("#pane-here") !== null)).toBe(true);
    if (browserName === "chromium") await expect(chat(page).locator("#composer-text")).toBeFocused();
    // the next new tab starts where it did -- the page's one pick, for every start box of it -- on the default harness
    await page.locator(".lay-tab-add").click();
    await expect(launcher(page).locator('.nt-chip[data-pop="nt:in"] .val')).toHaveText(`${GATHERER} › Ideas`);
    await expect(launcher(page).locator('.nt-chip[data-pop="nt:on"] .val')).toHaveText("Claude Code");
    expect(
      await page.evaluate(() => ["place", "harness"].map((k) => localStorage.getItem(`ag-platform-start-${k}`))),
    ).toEqual([JSON.stringify({ g: GATHERER, folder: ideas }), null]);
  } finally {
    await noFolders(page);
  }
});

test("the + menu's Agent line: its harness drop-down on the home's default -- Settings' [start] harness -- its machine on This Mac, or one of Settings' Machines", async ({
  page,
}) => {
  const asked: Record<string, unknown>[] = [];
  await sidebarAs(page, {
    home: startable("/work/demo", ["claude", "codex"], (home) => {
      home.start_harness = "codex";
      home.machines = [machine("local"), machine("vm"), machine("box", "unreachable")];
    }),
    answers: {
      "agents.create": (a) => {
        asked.push(a);
        return { session_id: CLAUDE_CHANNEL, gatherer: GATHERER };
      },
    },
  });
  await openSidebar(page);
  const row = side(page).locator("#agents .gatherer-row").first();
  await row.hover();
  await row.locator("button.new-actor").click();
  await expect(menuItem(page, "Agent")).toHaveCount(1);
  await expect(pick(page, "Harness")).toHaveValue("codex"); // (the default first)
  await expect(options(page, "Harness")).toHaveText(["Codex", "Claude Code"]);
  await expect(pick(page, "Machine")).toHaveValue("local");
  await expect(options(page, "Machine")).toHaveText(["This Mac", "vm", "box · unreachable"]);
  // the default: Codex, on This Mac -- no machine named
  await menuItem(page, "Agent").click();
  await expect.poll(() => asked).toEqual([{ group: GATHERER, cwd: "/work/demo", harness: "codex" }]);
  // both picked: Claude Code, its commands on vm, at its folder's last part under the home there
  await row.hover();
  await row.locator("button.new-actor").click();
  await pick(page, "Harness").selectOption("claude");
  await pick(page, "Machine").selectOption("vm");
  await expect(sidePopup(page)).toHaveCount(1); // (picking starts nothing: "Agent" does)
  expect(asked).toHaveLength(1);
  await menuItem(page, "Agent").click();
  await expect
    .poll(() => asked.at(-1))
    .toEqual({ group: GATHERER, cwd: "/work/demo", harness: "claude", machine: "vm", folder: "~/demo" });
});

test("the rail's card starts a new actor: its harness picked from a drop-down where the card was, its directory asked in a box there if it fails", async ({
  page,
}) => {
  const asked: Record<string, unknown>[] = [];
  await sidebarAs(page, {
    home: startable("/work/demo"),
    answers: {
      "agents.create": (a) => {
        asked.push(a);
        throw new Refusal("invalid", "no directory /gone");
      },
    },
  });
  await openSidebar(page);
  await side(page).locator("#agents .lb-fold").click();
  const rail = side(page).locator("#rail");
  await expect(rail.locator(".r-gname")).toBeVisible();
  await expect(rail.locator("button.new-actor, button.new-more")).toHaveCount(0); // none in the rail itself: in its cards
  await rail.locator(".r-gname").hover();
  const card = sideCard(page);
  await expect(card).toHaveClass(/live/);
  const plus = card.locator("button.new-actor");
  await expect(card.locator("button.new-more")).toHaveCount(1);
  await expect(plus).toHaveAttribute("aria-label", `New actor in ${GATHERER}`);
  const at = await settled(page);
  await plus.click();
  // its drop-down where the card was (the card gone), beside the rail
  await expect(sideCard(page)).toHaveCount(0);
  await expect(sideMenu(page).locator("[role=menuitem] .nm")).toHaveText(["Agent"]);
  await expect(sideMenu(page).locator(".hd")).toContainText(`New actor in ${GATHERER}`);
  const menu = await settled(page),
    frame = (await page.locator(SIDE).boundingBox())!;
  expect(menu.x).toBeGreaterThanOrEqual(frame.x + frame.width); // beside the rail, not over it
  expect(hungAlike(menu, at)).toBe(true);
  await pick(page, "Harness").selectOption("codex");
  await menuItem(page, "Agent").click();
  // started in the directory its newest actor works in; that failing, a box asks for one there, saying why
  await expect.poll(() => asked).toEqual([{ group: GATHERER, cwd: "/work/demo", harness: "codex" }]);
  const box = sideBox(page);
  await expect(box).toBeVisible();
  await expect(box.locator(".head")).toHaveText(`New actor in ${GATHERER}`);
  await expect(box.locator(".err")).toHaveText("no directory /gone");
  const input = box.getByRole("textbox", { name: "Working directory" });
  await expect(input).toHaveValue("/work/demo"); // the one tried
  await expect(input).toBeFocused();
  expect(hungAlike(await settled(page), at)).toBe(true);
  await input.fill("~/elsewhere");
  await box.getByRole("button", { name: "Claude Code" }).click();
  await expect.poll(() => asked.length).toBe(2);
  expect(asked[1]).toEqual({ group: GATHERER, cwd: "~/elsewhere", harness: "claude" });
  await expect(box.locator(".err")).toHaveText("no directory /gone"); // failed again: still open, for another try
  await expect(input).toHaveValue("~/elsewhere");
  await input.press("Escape"); // the page's: closed
  await expect(sidePopup(page)).toHaveCount(0);
});

test("on the home's one database, the Sidebar's head + is a group's: its menu's Agent opens a box for an actor on its own, its Coordinator agent one over everything", async ({
  page,
}) => {
  const started = "a1012e00-0000-4000-8000-0000000000f3";
  const state = { started: false };
  const asked: Record<string, unknown>[] = [];
  const routed = await sidebarAs(page, {
    home: startable("/work/demo", ["claude", "codex"], (home) => {
      home.merged = true;
      if (!state.started) return;
      const demo = (home.gatherers as Group[]).find((g) => g.name === GATHERER)!;
      const claude = demo.agents.find((a) => a.harness === "claude")!;
      const fresh = { ...claude, channel: started, status: "idle", last_user_message: null, name: null, last: null };
      (home.gatherers as Group[]).push({ ...demo, name: `self:${started}`, alone: true, agents: [fresh] });
    }),
    answers: {
      "agents.create": (a) => {
        asked.push(a);
        state.started = true;
        return { session_id: started, gatherer: `self:${started}`, harness: "claude" };
      },
    },
  });
  const held = await sidebarHeld(page, ["layout.set_start"]);
  await openSidebar(page);
  await expect(side(page).locator("#agents .gatherer.alone")).toHaveCount(0);
  const plus = side(page).locator(".aside-head button.alone-new");
  await expect(plus).toHaveAttribute("title", "New outside every group");
  await expect(side(page).locator("#agents .aside-head .act.crew")).toHaveCount(0); // its coordinator agent: in the menu
  await expect(plus).toHaveClass(/\bnew-more\b/); // a group's "+", in look: the "+" icon alone
  await expect(plus).toHaveText("");
  const groupPlus = side(page).locator("#agents .gatherer-row button.new-actor").first();
  await side(page).locator("#agents .gatherer-row").first().hover();
  const [head, row] = [(await plus.boundingBox())!, (await groupPlus.boundingBox())!];
  expect([head.width, head.height]).toEqual([row.width, row.height]); // the same size
  await plus.click();
  await expect(sideMenu(page).locator(".hd")).toContainText("New outside every group"); // and in use: its menu
  const lines = sideMenu(page).locator("[role=menuitem] .nm");
  await expect(lines.nth(0)).toHaveText("Agent");
  await expect(lines.nth(1)).toHaveText("Coordinator agent"); // (then the apps, each on its own)
  await expect(options(page, "Harness")).toHaveText(["Claude Code", "Codex"]);
  await expect(options(page, "Machine")).toHaveText([THIS_MACHINE]);
  await menuItem(page, "Agent").click(); // the box asks the directory first, as with no directory known
  const box = sideBox(page);
  await expect(box.locator(".head")).toHaveText("New actor on its own");
  await expect(box).toHaveClass(/alone-box/);
  await expect(box.getByRole("textbox", { name: "Working directory" })).toHaveValue("/work/demo");
  await expect(box.locator("button.go")).toHaveCount(2); // each harness that runs here
  await expect(box.locator("button.go").nth(0)).toContainText("Claude Code");
  await expect(box.locator("button.go").nth(1)).toContainText("Codex");
  await expect(box.locator(".note")).toHaveText(["Shares context with no group."]);
  const frame = (await page.locator(SIDE).boundingBox())!,
    b = (await plus.boundingBox())!,
    at = (await sidePopup(page).boundingBox())!;
  expect(at.y).toBeGreaterThanOrEqual(b.y + b.height); // below its button
  expect(at.x + at.width).toBeGreaterThan(frame.x + frame.width); // past the column's edge
  await expect(plus).toHaveAttribute("aria-expanded", "true");
  await box.locator("button.go", { hasText: "Claude Code" }).click();
  await expect.poll(() => asked).toEqual([{ group: GATHERER, cwd: "/work/demo", harness: "claude", alone: true }]);
  await expect(sidePopup(page)).toHaveCount(0); // started: closed
  await expect(plus).toHaveAttribute("aria-expanded", "false");
  await expect.poll(() => held.made("layout.set_start")).toEqual([{ place: { alone: true } }]);
  routed.again();
  await expect(side(page).locator("#agents .gatherer.alone .agent")).toHaveCount(1);
});

test("the Sidebar's head + offers the apps after its agents, each on its own: one with no agent opened in a group of one of its own", async ({
  page,
}) => {
  const id = "a1012e00a1012e00";
  const asked: Record<string, unknown>[] = [];
  await sidebarAs(page, {
    home: startable("/work/demo", ["claude"], (home) => {
      home.merged = true;
    }),
    answers: {
      "apps.open": (a) => {
        asked.push(a);
        return { id, app: "notepad", gatherer: `self:app:${id}`, folder: "/work/demo", title: "demo", data: {} };
      },
    },
  });
  const held = await sidebarHeld(page, ["layout.show"]);
  await openSidebar(page);
  await side(page).locator(".aside-head button.alone-new").click();
  const lines = sideMenu(page).locator("[role=menuitem] .nm");
  await expect(lines.nth(0)).toHaveText("Agent");
  await expect(lines.nth(1)).toHaveText("Coordinator agent");
  await expect(lines.filter({ hasText: /^Notepad$/ })).toHaveCount(1); // opened at once: no agent of its own
  await expect(lines.filter({ hasText: /^Scribe…$/ })).toHaveCount(1); // a box first: its agent's harness, its folder
  await expect(sideMenu(page).locator("[role=separator]")).toHaveCount(1); // between the agents and the apps
  await menuItem(page, "Notepad").click();
  // on its own: the group it names unread, at the latest active actor's directory
  await expect.poll(() => asked).toEqual([{ app: "notepad", group: GATHERER, folder: "/work/demo", alone: true }]);
  await expect
    .poll(async () => (await held.made("layout.show")).map((s) => [s.group, s.item]).at(-1))
    .toEqual([`self:app:${id}`, `app:${id}`]); // shown in its own group of one, no group of the home's
});

test("the Sidebar's head + starts an app with an agent of its own on its own: its box, then both in the agent's group of one", async ({
  page,
}) => {
  const sid = "a1012e00-0000-4000-8000-0000000000f4",
    id = "b1012e00b1012e00";
  const state = { started: false };
  const asked: Record<string, unknown>[] = [];
  // once started, its actor in its group of one (the app's own agent), as the homes then list it -- the Sidebar's and
  // the page's, which shows it
  const withIt = (home: Home) => {
    home.merged = true;
    if (!state.started) return home;
    const demo = (home.gatherers as Group[]).find((g) => g.name === GATHERER)!;
    const claude = demo.agents.find((a) => a.harness === "claude")!;
    const fresh = { ...claude, channel: sid, status: "idle", last_user_message: null, name: null, last: null };
    (home.gatherers as Group[]).push({ ...demo, name: `self:${sid}`, alone: true, agents: [fresh] });
    return home;
  };
  await homeAs(page, withIt);
  await sidebarAs(page, {
    home: startable("/work/demo", ["claude"], withIt),
    answers: {
      "apps.start": (a) => {
        asked.push(a);
        state.started = true;
        return {
          instance: { id, app: "scribe", gatherer: `self:${sid}` },
          session: { session_id: sid, gatherer: `self:${sid}` },
        };
      },
    },
  });
  const held = await sidebarHeld(page, ["layout.set_start", "layout.show"]);
  await openSidebar(page);
  await side(page).locator(".aside-head button.alone-new").click();
  await menuItem(page, "Scribe…").click();
  const box = sideBox(page);
  await expect(box.locator(".head")).toHaveText("New Scribe on its own");
  await expect(box).toHaveClass(/alone-box/);
  await expect(box.getByRole("textbox", { name: "Folder" })).toHaveValue("/work/demo");
  await box.locator("button.go").first().click();
  // its agent on its own, run under the group the head's Agent would run one under; the app in its group of one
  await expect
    .poll(() => asked)
    .toEqual([{ app: "scribe", group: GATHERER, cwd: "/work/demo", harness: "claude", alone: true }]);
  await expect.poll(() => held.made("layout.set_start")).toEqual([{ place: { alone: true } }]);
  await expect
    .poll(async () => (await held.made("layout.show")).map((s) => [s.group, s.item]))
    .toEqual([
      [`self:${sid}`, sid],
      [`self:${sid}`, `app:${id}`],
    ]);
});

test("with no directory known, the + menu's Agent opens the list's form for a new actor -- its harnesses' buttons, no app's: Enter starts the one chosen", async ({
  page,
}) => {
  const asked: Record<string, unknown>[] = [];
  await sidebarAs(page, {
    home: startable(null, ["claude"]),
    answers: {
      "agents.create": (a) => {
        asked.push(a);
        return { session_id: CLAUDE_CHANNEL, gatherer: GATHERER };
      },
    },
  });
  const held = await sidebarHeld(page, ["layout.set_start"]);
  await openSidebar(page);
  const row = side(page).locator("#agents .gatherer-row").first();
  await row.hover();
  await row.locator("button.new-actor").click();
  await menuItem(page, "Agent").click();
  const form = side(page).locator("form.newform");
  await expect(form).toBeVisible();
  await expect(form.locator(".desc")).toHaveText(`New actor in ${GATHERER}`);
  await expect(form.locator("button.primary")).toContainText("Claude Code"); // the one chosen: Enter's
  // an actor's start alone: Cancel and a button for each harness -- not Scribe, which starts with an agent of its own (the
  // menu's own line, opening its box); each fits in the form
  await expect(form.locator("button")).toHaveText(["Cancel", /Claude Code/]);
  await expect(form.locator(".app-mark")).toHaveCount(0);
  expect(await form.evaluate((f) => f.scrollWidth <= f.clientWidth && f.scrollHeight <= f.clientHeight)).toBe(true);
  const input = form.locator("input[name=cwd]");
  await expect(input).toBeFocused();
  await input.fill("/work/fresh");
  await input.press("Enter");
  await expect.poll(() => asked).toEqual([{ group: GATHERER, cwd: "/work/fresh", harness: "claude" }]);
  await expect(form).toHaveCount(0); // started: gone
  await expect.poll(() => held.made("layout.set_start")).toEqual([{ place: { g: GATHERER, folder: null } }]);
  // Cancel takes it away, nothing started
  await row.hover();
  await row.locator("button.new-actor").click();
  await menuItem(page, "Agent").click();
  await expect(form).toBeVisible();
  await form.getByRole("button", { name: "Cancel" }).click();
  await expect(form).toHaveCount(0);
  expect(asked).toHaveLength(1);
});

test("an app with an agent of its own started from the Sidebar's +: its box in the menu's place, then its panel above, its actor below, one task", async ({
  page,
  request,
}) => {
  const folder = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "ag-scribe-")));
  // the Sidebar's home with Claude Code set up here, whether or not it is on this machine (the menu offers no app with
  // an agent of its own without one); the actor's session is only made: no harness runs
  await sidebarAs(page, { home: startable(null, ["claude"]) });
  await openSidebar(page);
  const row = side(page).locator("#agents .gatherer-row").first();
  await row.hover();
  await row.locator("button.new-actor").click();
  await menuItem(page, "Scribe…").click();
  const box = sideBox(page);
  await expect(box.locator(".head")).toHaveText("New Scribe");
  await expect(sideMenu(page)).toHaveCount(0); // the box in the menu's place
  await expect(sidePopup(page)).toHaveCount(1);
  await box.getByRole("textbox", { name: "Folder" }).fill(folder);
  await box.locator("button.go").first().click();

  const panel = page.locator("#top-row > .app-pane[data-app=scribe]");
  await expect(panel).toHaveCount(1);
  await expect(panel).toHaveAttribute("aria-label", new RegExp(` · ${path.basename(folder)}$`)); // named by its folder
  expect(await panel.locator("iframe").getAttribute("src")).toMatch(new RegExp(`^${appOrigin("scribe")}/\\?`));
  const frame = panel.frameLocator("iframe");
  await expect(frame.locator("body[data-ready='1']")).toHaveCount(1);
  await expect(frame.locator("#folder")).toHaveText(folder);
  await expect(frame.locator("#agents")).toHaveText(/^[0-9a-f-]{36}$/);
  const sid = (await frame.locator("#agents").textContent()) || "";
  await expect(sidePopup(page)).toHaveCount(0); // started: closed
  // its actor below: the new one, shown, in a task with its app
  const task = side(page).locator("#agents .agent.task:has(> .a-main[aria-current=true])");
  await expect(task.locator(".t-faces .t-face")).toHaveCount(1);
  await expect(page.locator("#panes > .pane")).toHaveCount(1);
  const below = (await page.locator("#panes > .pane").boundingBox())!,
    above = (await panel.boundingBox())!;
  expect(above.y + above.height).toBeLessThanOrEqual(below.y);

  // the home as it was, for the tests after: its app closed, its actor (never started) forgotten
  const src = new URL((await panel.locator("iframe").getAttribute("src")) || "");
  expect(
    (
      await request.post("/api/apps/close", {
        data: { gatherer: src.searchParams.get("gatherer"), instance: src.searchParams.get("instance") },
      })
    ).ok(),
  ).toBe(true);
  const discarded = await request.post("/api/discard", { data: { session_id: sid } });
  expect(discarded.ok(), await discarded.text()).toBe(true);
});

test("an actor's + in the Sidebar starts a new agent in its directory, put in a task with it, shown", async ({
  page,
}) => {
  const asked: { call: string; args: Record<string, unknown> }[] = [];
  await sidebarAs(page, {
    home: startable("/work/demo"),
    answers: {
      "agents.create": (args) => {
        asked.push({ call: "agents.create", args });
        return { session_id: "new-1", gatherer: GATHERER, harness: "codex", cwd: "/work/demo" };
      },
      "tree.task": (args) => {
        asked.push({ call: "tree.task", args });
        return { task: 3, tasks: { [GATHERER]: { tasks: [{ id: 3, name: "" }], tasked: {} } }, attached: {} };
      },
    },
  });
  const held = await sidebarHeld(page, ["layout.set_start", "layout.show"]);
  await openSidebar(page);
  const row = sideRows(page).filter({ hasText: CLAUDE });
  await row.hover();
  await row.locator(".task-add").click();
  await expect(menuItem(page, "Agent")).toHaveCount(1); // (its note: a new agent in the same directory)
  await pick(page, "Harness").selectOption("codex");
  await menuItem(page, "Agent").click();
  await expect.poll(() => asked.map((x) => x.call)).toEqual(["agents.create", "tree.task"]);
  expect(asked[0].args).toEqual({ group: GATHERER, cwd: "/work/demo", harness: "codex" });
  expect(asked[1].args).toEqual({ group: GATHERER, items: [CLAUDE_CHANNEL, "new-1"] });
  await expect
    .poll(async () => (await held.made("layout.show")).at(-1))
    .toMatchObject({ group: GATHERER, item: "new-1", view: "files", focus: true });
  expect(await held.made("layout.set_start")).toEqual([]); // (added to a task: not where the next one starts)
});

test("an actor's + in the Sidebar adds an app to its task: its panel shown above it; the page's menu of the panel, from the task's card, closes the panel, the app left in the task", async ({
  page,
  request,
}) => {
  await openSidebar(page);
  const row = sideRows(page).filter({ hasText: CLAUDE });
  await row.locator(".a-main").click();
  await expect(page.locator("#pane-here")).toBeVisible();
  await row.hover();
  await row.locator(".task-add").click();
  await menuItem(page, "Notepad").click();
  const pane = page.locator("#top-row > .app-pane[data-app=notepad]");
  await expect(pane).toHaveCount(1);
  await expect(pane.frameLocator("iframe").locator("body[data-ready='1']")).toHaveCount(1);
  const task = side(page).locator("#agents .agent.task");
  await expect(task).toHaveCount(1); // the actor and its app, one task
  const src = new URL((await pane.locator("iframe").getAttribute("src")) || "");
  await closePanel(page, pane); // (no row of its own: its row in the task's card, a popup of the Sidebar's)
  await expect(page.locator("#top-row > .app-pane")).toHaveCount(0);
  await expect(task).toHaveCount(1); // the app open still, in the task

  // the home as it was, for the tests after: its app closed
  const closed = await request.post("/api/apps/close", {
    data: { gatherer: src.searchParams.get("gatherer"), instance: src.searchParams.get("instance") },
  });
  expect(closed.ok(), await closed.text()).toBe(true);
});

test("an app's row right-clicked in the Sidebar: the page's menu of its panel there, Close panel closing it, its row kept", async ({
  page,
  request,
}) => {
  await openSidebar(page);
  const head = side(page).locator("#agents .gatherer-row").first();
  await head.hover();
  await head.locator("button.new-actor").click();
  await menuItem(page, "Notepad").click();
  const pane = page.locator("#top-row > .app-pane[data-app=notepad]");
  await expect(pane).toHaveCount(1);
  const src = new URL((await pane.locator("iframe").getAttribute("src")) || "");
  const row = side(page).locator(`#agents .app-row[data-instance="${src.searchParams.get("instance")}"]`);
  await expect(row).toHaveCount(1);
  const menu = await panelMenu(page, pane);
  // hung where the row was pressed, over the Sidebar's column
  const [r, m] = [(await row.boundingBox())!, (await menu.boundingBox())!];
  expect(m.x).toBeGreaterThan(r.x);
  expect(m.x).toBeLessThan(r.x + r.width);
  await menu.getByRole("menuitem", { name: /Close panel/ }).click();
  await expect(page.locator("#top-row > .app-pane")).toHaveCount(0);
  await expect(row).toHaveCount(1); // the app open still
  // its panel not in sight: the browser's own menu, not the page's
  await row.click({ button: "right" });
  await expect(page.locator(".row-menu[role=menu]")).toHaveCount(0);

  const closed = await request.post("/api/apps/close", {
    data: { gatherer: src.searchParams.get("gatherer"), instance: src.searchParams.get("instance") },
  });
  expect(closed.ok(), await closed.text()).toBe(true);
});
