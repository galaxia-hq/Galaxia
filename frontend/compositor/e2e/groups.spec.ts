// Moves between groups (apps/sidebar/panel/src/list/group-moves.ts; Groups' features/groups/; groups.py): in the home's
// one database, Manage groups asks first -- who moves, from which group to which -- and moves only once the reader says
// so; the list's drags only refile (step 35): an actor dragged onto another group is filed there at once, keeping its
// own group (drawn there, its group said under its name, not also in its own group's box), a folder carried there with
// its app, keeping the group it gave (the app's pane as it was), an actor on its own dropped on a group placed there,
// on its own still. A folder dragged outside every group is a group of its own, and an actor dragged there is on its own
// (in the list at once, the test's home having no start group; in Manage groups, each asked first); a folder holding
// its group's only one of an app stays in its group (an app's own agent takes that along: groups-app-agents.spec.ts);
// with a database per gatherer, a drop into another group is refused, as every one was before.
import type { Page } from "@playwright/test";
import { expect, galaxiaAs, homeRouted, homeStill, oneProcess, test } from "./test";
import { CLAUDE, GATHERER, open } from "./home";
import { appsFoundAs, listAppsAs, listCalls } from "./list-calls";
import { appsTreeAs, withViews, type ListViews } from "./list-tree";
import {
  closeManage,
  dragOutside,
  groupsCalls,
  groupsHome,
  manage,
  mgRow,
  panel,
  question,
  type Listed,
} from "./manage";
import { drag, side } from "./sidebar";
import { treeNow as treeNowOf } from "../../../galaxia/testing/e2e/tree";

oneProcess(); // (hovers, drags and pulls across frames: e2e/test.ts)

const LAB = "lab";
const LAB_ACTOR = "Lab notes";

type Agent = { channel: string; harness?: string; [k: string]: unknown };
type Group = { name: string; agents: Agent[]; [k: string]: unknown };

// The server's home, with a second group, `lab`, of one actor -- on the home's one database (`merged`) or not. Once
// `filed` names a channel, it is filed under lab's node, demo's still (tree.move's `keep`), as the server lists it after
// the drop: in the home and in each group's apps' list.
async function twoGroups(page: Page, merged: boolean, filed: { channel: string | null }) {
  const filedIn = <T>(got: T): T => {
    const t = got as { items?: Record<string, string> };
    if (filed.channel) t.items = { ...t.items, [filed.channel]: `group:${LAB}` };
    return got;
  };
  await groupsHome(page, (home) => {
    const demo = (home.gatherers as Group[]).find((x) => x.name === GATHERER)!;
    const codex = demo.agents.find((a) => a.harness === "codex")!;
    const lab: Group = {
      ...demo,
      name: LAB,
      agents: [
        {
          ...codex,
          channel: "1ab00000-0000-4000-8000-0000000000a1",
          session: null,
          status: "idle",
          last_user_message: LAB_ACTOR,
          name: null,
        },
      ],
    };
    (home.gatherers as Group[]).push(lab);
    return filedIn({ ...home, merged });
  });
  await listAppsAs(page, (got) => filedIn(got));
}

const row = (page: Page, text: string) => side(page).locator("#agents .agent", { hasText: text });
const groupRow = (page: Page, name: string) => side(page).locator("#agents .gatherer-row", { hasText: name });
const inGroup = (page: Page, name: string, text: string) =>
  side(page)
    .locator("#agents .gatherer", { has: side(page).locator(".gatherer-row", { hasText: name }) })
    .locator(".agent", { hasText: text });

test("in the home's one database, an actor dragged onto another group is filed there at once in the list, keeping its group; asked first in Manage groups", async ({
  page,
}) => {
  const filed = { channel: null as string | null };
  await twoGroups(page, true, filed);
  let claude = "";
  const asked = await listCalls(
    page,
    (c) => {
      filed.channel = claude;
      return { filed: { group: GATHERER, items: c.items, to: c.to } };
    },
    /^tree\./,
  ); // the list's
  const calls = await groupsCalls(page, (c) =>
    c.call === "tree.move" && c.plan
      ? {
          actors: c.items,
          from: GATHERER,
          to: LAB,
          folder: null,
          before: { [GATHERER]: 2, [LAB]: 1 },
          after: { [GATHERER]: 1, [LAB]: 2 },
        }
      : {},
  );
  await open(page);
  claude = (await row(page, CLAUDE).getAttribute("data-key"))!.slice(GATHERER.length + 1); // `${group}/${channel}`
  const dialog = question(page);

  await manage(page); // in Manage groups: asked first, saying who starts and stops sharing
  await mgRow(page, CLAUDE).dragTo(mgRow(page, LAB));
  await expect(dialog.locator("h3")).toHaveText(`Move to the ${LAB} group?`);
  await expect(dialog.locator(".mv-line").first()).toHaveText(
    `${CLAUDE} moves from the ${GATHERER} group (1 other) to the ${LAB} group (1 other).`,
  );
  await expect(dialog.locator(".mv-line").nth(1)).toContainText(`share context with the actors of ${LAB}`);
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toBeHidden();
  const plan = { call: "tree.move", to: `group:${LAB}`, items: [claude], group: GATHERER, plan: true };
  expect(calls).toEqual([plan]); // asked
  expect(asked).toEqual([]); // nothing moved
  await closeManage(page);
  await expect(inGroup(page, GATHERER, CLAUDE)).toBeVisible();

  await drag(page, row(page, CLAUDE), groupRow(page, LAB)); // in the list: filed there at once, its group kept
  await expect
    .poll(() => asked.at(-1))
    .toEqual({ call: "tree.move", to: `group:${LAB}`, items: [claude], group: GATHERER, keep: true });
  expect(asked.map((b) => b.call)).toEqual(["tree.move"]);
  expect(calls).toEqual([plan]);
  await expect(dialog).toBeHidden();
  const guest = inGroup(page, LAB, CLAUDE); // drawn in lab's box, its own group said under its name
  await expect(guest.locator(".guest-of")).toHaveText(GATHERER);
  await expect(guest).toHaveAttribute("data-key", `${GATHERER}/${claude}`); // demo's still
  await expect(inGroup(page, GATHERER, CLAUDE)).toHaveCount(0); // not also in its own group's box
});

test("with a database per gatherer, a drop into another group is refused, as before", async ({ page }) => {
  await twoGroups(page, false, { channel: null });
  const asked = await listCalls(
    page,
    () => {
      throw new Error("not asked");
    },
    /^tree\./,
  );
  await open(page);
  await drag(page, row(page, CLAUDE), groupRow(page, LAB));
  await expect(question(page)).toHaveCount(0);
  await expect(inGroup(page, GATHERER, CLAUDE)).toBeVisible();
  expect(asked).toEqual([]);
});

test("in the home's one database, a folder dragged outside every group is a group of its own: at once in the list, asked first in Manage groups", async ({
  page,
}) => {
  const state = { split: false, claude: "" };
  // (demo's folder Work, holding Claude Code, till it is split: in the home and in each group's apps' list)
  const tree = (): Partial<ListViews> =>
    state.split
      ? {}
      : { folders: { [GATHERER]: { folders: [{ id: 7, parent: null, name: "Work" }], filed: { [state.claude]: 7 } } } };
  await groupsHome(page, (home) => {
    const demo = home.gatherers.find((x) => x.name === GATHERER) as Group;
    const claude = demo.agents.find((a) => a.harness === "claude")!;
    state.claude = claude.channel;
    if (state.split) {
      home.gatherers.push({ ...demo, name: "Work", agents: [claude] });
      demo.agents = demo.agents.filter((a) => a.channel !== claude.channel);
    } else withViews(home, tree);
    home.merged = true;
    return home;
  });
  await appsTreeAs(page, tree);
  const asked = await listCalls(
    page,
    () => {
      state.split = true;
      return { split: { group: "Work", actors: [state.claude], from: GATHERER } };
    },
    /^tree\./,
  );
  const calls = await groupsCalls(page);
  await open(page);
  const outside = side(page).locator("#agents .outside-drop");
  await expect(outside).toBeHidden(); // shown only while a folder is dragged
  const dialog = question(page);
  await manage(page); // in Manage groups: asked first
  await dragOutside(page, mgRow(page, "Work"), panel(page), "Outside every group: a group of its own");
  await expect(dialog.locator("h3")).toHaveText("Make Work a group of its own?");
  await expect(dialog.locator(".mv-line").first()).toHaveText(
    "The folder Work becomes a group of its own, with its contents at the top. " +
      `Its actor leaves the ${GATHERER} group (1 other) for it.`,
  );
  await dialog.getByRole("button", { name: "Cancel" }).click();
  expect(asked).toEqual([]);
  expect(calls).toEqual([]); // asked, nothing made
  await closeManage(page);
  // in the list: at once
  await dragOutside(
    page,
    side(page).locator("#agents .folder-line", { hasText: "Work" }),
    side(page).locator("#agents"),
    "Outside every group: a group of its own",
  );
  await expect.poll(() => asked).toEqual([{ call: "tree.make_group", node: "folder:7", top: true }]);
  await expect(dialog).toBeHidden();
  await expect(inGroup(page, "Work", CLAUDE)).toBeVisible();
  await expect(outside).toBeHidden();
});

test("in the home's one database, an actor dragged outside every group is on its own: at once in the list, asked first in Manage groups; dropped on a group, placed there on its own still", async ({
  page,
}) => {
  const state = { alone: false, claude: "" };
  await groupsHome(page, (home) => {
    const demo = home.gatherers.find((x) => x.name === GATHERER) as Group;
    const claude = demo.agents.find((a) => a.harness === "claude")!;
    state.claude = claude.channel;
    if (state.alone) {
      home.gatherers.push({ ...demo, name: `self:${claude.channel}`, alone: true, agents: [claude] });
      demo.agents = demo.agents.filter((a) => a.channel !== claude.channel);
    }
    home.merged = true;
    return home;
  });
  const asked = await listCalls(
    page,
    (c) => {
      if (c.call !== "tree.alone") return {}; // (placed in a group: nothing to answer)
      state.alone = true;
      return { alone: { group: `self:${state.claude}`, actors: [state.claude], from: GATHERER } };
    },
    /^tree\./,
  );
  const calls = await groupsCalls(page);
  await open(page);
  const dialog = question(page);
  await manage(page); // in Manage groups: asked first
  await dragOutside(page, mgRow(page, CLAUDE), panel(page), "Outside every group: on its own");
  await expect(dialog.locator("h3")).toHaveText("Take it out of every group?");
  await expect(dialog.locator(".mv-line").first()).toContainText(
    `${CLAUDE} leaves the ${GATHERER} group (1 other) and works on its own`,
  );
  await dialog.getByRole("button", { name: "Cancel" }).click();
  expect(asked).toEqual([]);
  expect(calls).toEqual([]); // asked, nothing done
  await closeManage(page);
  // in the list: at once
  await dragOutside(page, row(page, CLAUDE), side(page).locator("#agents"), "Outside every group: on its own");
  await expect.poll(() => asked).toEqual([{ call: "tree.alone", group: GATHERER, item: state.claude }]);
  await expect(dialog).toBeHidden();
  const lone = side(page).locator("#agents .gatherer.alone");
  await expect(lone.locator(".alone-head")).toHaveCount(0); // no "own context" head
  await expect(lone.locator(".agent", { hasText: CLAUDE })).toBeVisible();
  await expect(inGroup(page, GATHERER, CLAUDE)).toHaveCount(0);

  // dropped on a group: placed there, on its own still (no group changes on a drop)
  await drag(page, lone.locator(".agent", { hasText: CLAUDE }), groupRow(page, GATHERER));
  await expect
    .poll(() => asked.at(-1))
    .toEqual({ call: "tree.move", to: `group:${GATHERER}`, nodes: [`group:self:${state.claude}`] });
  await expect(dialog).toBeHidden();
});

// An actor on its own from its start (apps/sidebar/panel/src/list/group-moves.ts's aloneNew): the list head's "+" beside its folder button opens a
// box -- the directory the latest active actor works in, each harness that runs here (Codex too: its session is kept
// under the platform's id from its start) -- and starts one on its own, run under the shown actor's group,
// listed as its own row; with a database per gatherer there is none
async function startingAlone(page: Page, merged: boolean, started: string) {
  const state = { started: false };
  await homeRouted(page, (home) => {
    const demo = home.gatherers.find((x: Group) => x.name === GATHERER) as Group;
    for (const a of demo.agents) a.cwd = "/work/demo";
    home.harnesses = ["claude", "codex"];
    for (const h of home.harnesses) home.harness_info[h] = { ...home.harness_info[h], runs: true };
    if (state.started) {
      const claude = demo.agents.find((a) => a.harness === "claude")!;
      const fresh = { ...claude, channel: started, status: "idle", last_user_message: null, name: null, last: null };
      home.gatherers.push({ ...demo, name: `self:${started}`, alone: true, agents: [fresh] });
    }
    home.merged = merged;
    return home;
  });
  await homeStill(page);
  const asked: Record<string, unknown>[] = [];
  await galaxiaAs(page, {
    "agents.create": (body) => {
      asked.push(body);
      state.started = true;
      return { session_id: started, gatherer: `self:${started}`, harness: "claude" };
    },
  });
  return asked;
}

test("with a database per gatherer, the list head has no + for an actor on its own", async ({ page }) => {
  await startingAlone(page, false, "a1012e00-0000-4000-8000-0000000000f2");
  await open(page);
  await expect(side(page).locator(".aside-head button.gf-new")).toBeVisible();
  await expect(side(page).locator(".aside-head button.alone-new")).toHaveCount(0);
});

// An actor on its own (apps/sidebar/panel/src/list/groups.ts's aloneShut): open, its row at the top with its ×; closed, it leaves the top for
// a line at the list's end, "1 closed", folded till opened (kept in this browser) -- never "hidden" as a
// group is; in the rail, that line only once its foot shows the closed ones
test("an actor on its own, closed, goes from the top of the list into a closed line at its end", async ({ page }) => {
  const state = { closed: false, claude: "" };
  await homeRouted(page, (home) => {
    const demo = home.gatherers.find((x: Group) => x.name === GATHERER) as Group;
    const claude = demo.agents.find((a) => a.harness === "claude")!;
    state.claude = claude.channel;
    const name = `self:${claude.channel}`;
    const lone = state.closed
      ? { ...claude, status: "closed", running: false, session: null, last: 0, user_turn_last: 0 } // seen since: not
      : // "Finished"
        {
          ...claude,
          status: "idle",
          running: false,
          chattable: true,
          session: { session_id: claude.channel, gatherer: name, status: "idle", pid: 4242, terminal: false, kept: 0 },
        };
    // a week and more since it did anything: a group so old is hidden, an actor on its own never
    home.gatherers.push({ ...demo, name, alone: true, agents: [lone], last: home.now - 30 * 86400 });
    demo.agents = demo.agents.filter((a) => a.channel !== claude.channel);
    home.merged = true;
    return home;
  });
  await homeStill(page);
  const stopped: string[] = [];
  await listCalls(
    page,
    (c) => {
      stopped.push(String(c.channel));
      state.closed = true;
      return null;
    },
    /^agents\.close$/,
  );
  await open(page);
  const top = side(page).locator("#agents .gatherer.alone:not(.shut)");
  const shut = side(page).locator("#agents .gatherer.alone.shut");
  await expect(top.locator(".agent", { hasText: CLAUDE })).toBeVisible();
  await expect(top).not.toContainText("own context");
  await expect(shut).toHaveCount(0);
  await top.locator(".agent", { hasText: CLAUDE }).hover();
  await top.locator(".close-btn").click();
  await expect.poll(() => stopped).toEqual([state.claude]); // (asked on the Sidebar's own connection)

  await page.reload();
  await expect(side(page).locator("#agents")).toContainText(GATHERER);
  await expect(top).toHaveCount(0);
  await expect(side(page).locator("#hidden-gatherers")).toHaveCount(0);
  const line = shut.locator(".fold-line");
  await expect(line).toHaveText("▸ 1 closed");
  await expect(shut.locator(".agent")).toHaveCount(0);
  await line.click();
  await expect(line).toHaveText("▾ 1 closed");
  await expect(shut.locator(".agent", { hasText: CLAUDE })).toBeVisible();
  const order = await side(page)
    .locator("#agents")
    .evaluate((n) =>
      [...n.querySelectorAll(".gatherer")].map((g) => (g.classList.contains("shut") ? "shut" : "group")),
    );
  expect(order.at(-1)).toBe("shut"); // at the list's end
  await page.reload();
  await expect(shut.locator(".agent", { hasText: CLAUDE })).toBeVisible(); // kept open in this browser

  // the rail: nothing of it till the foot shows the closed ones; then its line, open as the list's is
  await side(page).locator("#agents .lb-fold").click();
  const rail = side(page).locator("#rail");
  await expect(rail.locator(".r-alone")).toHaveCount(0);
  await expect(rail.locator(".r-actor", { hasText: CLAUDE })).toHaveCount(0);
  await rail.locator(".r-show-hd").hover();
  await rail.locator(".r-check", { hasText: "closed" }).click();
  await expect(rail.locator(".r-alone.shut .r-fold")).toHaveText("▾ 1 closed");
  await expect(rail.locator(".r-alone.shut .r-fold")).toHaveAttribute("title", "1 closed: hide it");
  await expect(rail.locator(".r-alone.shut .r-actor", { hasText: CLAUDE })).toBeVisible();
});

// The apps found, the Notepad's manifest saying it has `mode` instances
const notepadOf = (mode: string) => (l: Listed) => ({
  ...l,
  apps: l.apps.map((a) => (a.name === "notepad" ? { ...a, instances: mode } : a)),
});

// demo's folder Work, holding Claude Code and the Notepad n1, in `got` (a home, a group's apps' list): in demo, or once
// `state.carried` (tree.move's `keep`) under lab's node, its actor and app demo's still, its setting pinned to demo, the
// group it gave
function withWork<T>(got: T, state: { carried: boolean; claude: string }): T {
  const filed = { [state.claude]: 7, "app:n1": 7 };
  const folders = [{ id: 7, parent: null, name: "Work" }];
  withViews(got, { folders: { [state.carried ? LAB : GATHERER]: { folders, filed } } });
  const t = got as { nodes?: { id: string }[] };
  if (state.carried) t.nodes = (t.nodes || []).map((n) => (n.id === "folder:7" ? { ...n, group: GATHERER } : n));
  return got;
}

// The home of twoGroups, merged, with a folder Work in demo holding Claude Code and a Notepad, "Shopping list" (n1),
// listed as an app of `mode` instances, demo's wherever Work is (withWork: in the home, and in each group's apps' list)
async function appInFolder(page: Page, mode: string, state: { carried: boolean; claude: string }) {
  await groupsHome(
    page,
    (home) => {
      const demo = home.gatherers.find((x) => x.name === GATHERER) as Group;
      const claude = demo.agents.find((a) => a.harness === "claude")!;
      state.claude = claude.channel;
      home.gatherers.push({ ...demo, name: LAB, agents: [] });
      withWork(home, state);
      home.merged = true;
      // (and as Manage groups reads its open apps: the home's)
      home.instances = {
        n1: {
          id: "n1",
          app: "notepad",
          gatherer: GATHERER,
          folder: null,
          title: "Shopping list",
          name: "",
          attached: [claude.channel],
        },
      };
      home.app_groups = { ...(home.app_groups as Record<string, string> | undefined), n1: GATHERER };
      return home;
    },
    notepadOf(mode),
  );
  // the apps found (the page's, /api/apps), and a group's open (the list's, apps.list of its group): Notepad's
  // manifest saying it has `mode` instances, n1 open in demo
  const listed = (got: Record<string, unknown>, g: string | null) => {
    got.apps = ((got.apps || []) as { name: string }[]).map((a) =>
      a.name === "notepad" ? { ...a, instances: mode } : a,
    );
    got.instances =
      g === GATHERER
        ? [{ id: "n1", app: "notepad", gatherer: GATHERER, folder: null, title: "Shopping list", data: {} }]
        : [];
    got.attached = g === GATHERER ? { n1: [state.claude] } : {};
    return got;
  };
  await appsFoundAs(page, (got) => listed(got, null));
  await listAppsAs(page, (got, g) => withWork(listed(got, g), state));
}

// the folder Work opened, from the keyboard: its line's buttons, shown on hover, lie over its name
async function openWork(page: Page) {
  await side(page).locator("#agents .folder-line .fbtn", { hasText: "Work" }).focus();
  await page.keyboard.press("Enter");
}

test("in the home's one database, an app in a folder that moves goes with it: asked in Manage groups; in the list carried at once, keeping its group, its pane as it was", async ({
  page,
}) => {
  const state = { carried: false, claude: "" };
  await appInFolder(page, "many", state);
  const asked = await listCalls(
    page,
    async () => {
      state.carried = true;
      return {
        carried: { node: "folder:7", to: `group:${LAB}`, group: GATHERER },
        ...(await treeNowOf(page, (tree) => withWork(tree, state))), // (the list's tree after it)
      };
    },
    /^tree\./,
  ); // the list's
  const calls = await groupsCalls(page, () => ({
    actors: [state.claude],
    apps: [{ id: "n1", app: "notepad", title: "Shopping list" }],
    from: GATHERER,
    to: LAB,
    folder: 7,
    before: {},
    after: {},
  }));
  await open(page);
  await openWork(page); // what is in it shown
  await side(page).locator("#agents .agent.app-row", { hasText: "Shopping list" }).click(); // its pane open
  const frame = page.locator("#top-row .app-frame"); // (its pane's, above the actors': not an agent pane's, Chat's)
  await expect(frame).toHaveAttribute("src", new RegExp(`gatherer=${GATHERER}&instance=n1`));
  const dialog = question(page);
  await manage(page);
  await mgRow(page, "Work").dragTo(mgRow(page, LAB));
  await expect(dialog.locator("h3")).toHaveText(`Move to the ${LAB} group?`);
  await expect(dialog.locator(".mv-line").last()).toHaveText("The app Notepad (Shopping list) goes with them.");
  await dialog.getByRole("button", { name: "Cancel" }).click();
  expect(calls).toEqual([{ call: "tree.move", to: `group:${LAB}`, nodes: ["folder:7"], plan: true }]);
  await closeManage(page);
  await drag(page, side(page).locator("#agents .folder-line", { hasText: "Work" }), groupRow(page, LAB)); // in the list: at once
  await expect.poll(() => asked).toEqual([{ call: "tree.move", to: `group:${LAB}`, nodes: ["folder:7"], keep: true }]);
  await expect(dialog).toBeHidden();
  const lab = side(page).locator("#agents > .gatherer", {
    has: side(page).locator(":scope > .gatherer-row", { hasText: LAB }),
  });
  await expect(lab.locator(".folder-line", { hasText: "Work" }).locator(".f-group")).toHaveText(GATHERER); // in lab, giving demo
  await openWork(page);
  await expect(lab.locator(".agent.app-row", { hasText: "Shopping list" }).locator(".guest-of")).toHaveText(GATHERER);
  await expect(frame).toHaveCount(1); // the same pane, not opened again for lab: its app is demo's still
  await expect(frame).toHaveAttribute("src", new RegExp(`gatherer=${GATHERER}&instance=n1`));
});

test("in the home's one database, a folder holding its group's only one of an app stays in its group", async ({
  page,
}) => {
  const state = { carried: false, claude: "" };
  await appInFolder(page, "one", state);
  const asked = await listCalls(
    page,
    () => {
      throw new Error("not asked");
    },
    /^tree\./,
  );
  await open(page);
  await openWork(page);
  await expect(side(page).locator("#agents .agent.app-row", { hasText: "Shopping list" })).toBeVisible();
  await drag(page, side(page).locator("#agents .folder-line", { hasText: "Work" }), groupRow(page, LAB));
  await expect(question(page)).toHaveCount(0);
  expect(asked).toEqual([]);
});
