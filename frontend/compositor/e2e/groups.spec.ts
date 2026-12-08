// Moves between groups in the list (apps/sidebar/panel/src/list/group-moves.ts; groups.py): in the home's one database,
// the list's drags only refile (step 35): an actor dragged onto another group is filed there at once, keeping its own
// group (drawn there, its group said under its name, not also in its own group's box), a folder carried there with its
// app, keeping the group it gave (the app's pane as it was), an actor on its own dropped on a group placed there, on its
// own still. Outside every group is the list's top, its start group's: a folder or an actor dragged there is filed at
// that group's top at once, keeping its own group; with no start group among the home's groups (the test's home's,
// "default" where none is set, is none of them) neither has anywhere there -- the place isn't offered, nothing is
// asked. A folder holding its group's only one of an app stays in its group (an app's own agent takes that along:
// groups-app-agents.spec.ts); with a database per gatherer, a drop into another group is refused, as every one was
// before. (Manage groups moves no actor or folder: it merges a whole group, groups-merge.spec.ts.)
import type { Page } from "@playwright/test";
import { expect, galaxiaAs, homeRouted, homeStill, oneProcess, test } from "./test";
import { CLAUDE, GATHERER, open } from "./home";
import { appsFoundAs, listAppsAs, listCalls } from "./list-calls";
import { appsTreeAs, withViews, type ListViews } from "./list-tree";
import { dragNowhere, dragOutside, groupsHome, question, type HomeJson, type Listed } from "./manage";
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

test("in the home's one database, an actor dragged onto another group is filed there at once in the list, keeping its group", async ({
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
  );
  await open(page);
  claude = (await row(page, CLAUDE).getAttribute("data-key"))!.slice(GATHERER.length + 1); // `${group}/${channel}`
  const dialog = question(page);
  await expect(inGroup(page, GATHERER, CLAUDE)).toBeVisible();

  await drag(page, row(page, CLAUDE), groupRow(page, LAB)); // filed there at once, its group kept
  await expect
    .poll(() => asked.at(-1))
    .toEqual({ call: "tree.move", to: `group:${LAB}`, items: [claude], group: GATHERER, keep: true });
  expect(asked.map((b) => b.call)).toEqual(["tree.move"]);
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

// demo's Claude Code, as the server lists it
const demoClaude = (home: HomeJson) =>
  home.gatherers.find((x) => x.name === GATHERER)!.agents.find((a) => a.harness === "claude")!;
// The home with no start group among its groups: none set, its top "default" -- none of them
const noStart = (home: HomeJson): HomeJson => {
  delete home.start_group;
  return home;
};
// The home with a second group, `lab`, of no actor, its start group: the list's top (step 35), drawn there with no head
const labStarts = (home: HomeJson): HomeJson => {
  const demo = home.gatherers.find((x) => x.name === GATHERER)!;
  home.gatherers.push({ ...demo, name: LAB, agents: [] });
  home.start_group = LAB;
  return home;
};
// Work, a folder of group `at`'s holding Claude Code (`claude`)
const work = (at: string, claude: string): Partial<ListViews> => ({
  folders: { [at]: { folders: [{ id: 7, parent: null, name: "Work" }], filed: { [claude]: 7 } } },
});
const workLine = (page: Page) => side(page).locator("#agents .folder-line", { hasText: "Work" });
// A group's apps' list as read (`got`), the latest `now` read so kept (`state.read`); and a tree changed since, as the
// home read after the change has it: its `now` no earlier than that (the home held still keeps its first read's), else
// the list would leave its tree for the apps' lists' read before (seen.ts's takeTree)
const readAt = <T extends object>(state: { read: number }, got: T): T => {
  state.read = Math.max(state.read, Number((got as { now?: number }).now) || 0);
  return got;
};
const laterRead = <T extends object>(got: T, read: number): T => {
  const t = got as { now?: number };
  t.now = Math.max(Number(t.now) || 0, read);
  return got;
};

test("in the home's one database, with no start group among its groups, a folder has nowhere outside every group: the place isn't offered, nothing asked", async ({
  page,
}) => {
  const state = { claude: "" };
  const tree = () => work(GATHERER, state.claude); // (in the home and in each group's apps' list)
  await groupsHome(page, (home) => {
    state.claude = demoClaude(home).channel;
    withViews(home, tree);
    home.merged = true;
    return noStart(home);
  });
  await appsTreeAs(page, tree);
  const asked = await listCalls(
    page,
    () => {
      throw new Error("not asked");
    },
    /^tree\./,
  );
  await open(page);
  await expect(workLine(page)).toHaveAttribute("data-key", `${GATHERER}/folder:7`);
  await dragNowhere(page, workLine(page), side(page).locator("#agents"), `${GATHERER}/folder:7`);
  await expect(question(page)).toHaveCount(0);
  await expect(workLine(page)).toHaveAttribute("data-key", `${GATHERER}/folder:7`); // demo's still
  expect(asked).toEqual([]);
});

test("in the home's one database, a folder dragged outside every group is filed at the list's top, its start group's, keeping its group: at once", async ({
  page,
}) => {
  const state = { moved: false, claude: "", read: 0 };
  // (Work in demo; once moved, under lab's node -- the start group's -- its group setting demo's, as tree.move's `keep`
  // leaves a folder that had none: in the home, as read after the move (laterRead), and in each group's apps' list)
  const tree = <T extends object>(got: T): T => {
    withViews(got, work(state.moved ? LAB : GATHERER, state.claude));
    const t = got as { nodes?: Record<string, unknown>[] };
    if (!state.moved) return got;
    t.nodes = (t.nodes ?? []).map((n) => (n.id === "folder:7" ? { ...n, group: GATHERER } : n));
    return laterRead(got, state.read);
  };
  await groupsHome(page, (home) => {
    state.claude = demoClaude(home).channel;
    home.merged = true;
    return tree(labStarts(home));
  });
  await listAppsAs(page, (got) => tree(readAt(state, got)));
  const asked = await listCalls(
    page,
    () => {
      state.moved = true;
      return {};
    },
    /^tree\./,
  );
  await open(page);
  const outside = side(page).locator("#agents .outside-drop");
  await expect(outside).toBeHidden(); // shown only while a drag may go there
  const dialog = question(page);
  await expect(workLine(page)).toHaveAttribute("data-key", `${GATHERER}/folder:7`);
  await dragOutside(page, workLine(page), side(page).locator("#agents"), "At the list's top, its group kept");
  await expect.poll(() => asked).toEqual([{ call: "tree.move", to: `group:${LAB}`, nodes: ["folder:7"], keep: true }]);
  await expect(dialog).toBeHidden();
  await expect(workLine(page)).toHaveAttribute("data-key", `${LAB}/folder:7`); // at the list's top: lab's
  await expect(workLine(page).locator(".f-group")).toHaveText(GATHERER); // what starts in it goes into demo still
  await workLine(page).locator(".fbtn").click(); // opened: Claude Code in it, demo's still
  await expect(row(page, CLAUDE)).toHaveAttribute("data-key", `${GATHERER}/${state.claude}`);
  await expect(row(page, CLAUDE).locator(".guest-of")).toHaveText(GATHERER);
  await expect(inGroup(page, GATHERER, CLAUDE)).toHaveCount(0); // not also in its own group's box
  await expect(outside).toBeHidden();
});

test("in the home's one database, with no start group among its groups, an actor has nowhere outside every group: the place isn't offered, nothing asked", async ({
  page,
}) => {
  const state = { claude: "" };
  await groupsHome(page, (home) => {
    state.claude = demoClaude(home).channel;
    home.merged = true;
    return noStart(home);
  });
  const asked = await listCalls(
    page,
    () => {
      throw new Error("not asked");
    },
    /^tree\./,
  );
  await open(page);
  await expect(inGroup(page, GATHERER, CLAUDE)).toBeVisible();
  await dragNowhere(page, row(page, CLAUDE), side(page).locator("#agents"), `${GATHERER}/${state.claude}`);
  await expect(question(page)).toHaveCount(0);
  await expect(inGroup(page, GATHERER, CLAUDE)).toBeVisible(); // in demo's box still
  expect(asked).toEqual([]);
});

test("in the home's one database, an actor dragged outside every group is filed at the list's top, its start group's, keeping its group: at once", async ({
  page,
}) => {
  const state = { moved: false, claude: "", read: 0 };
  // (once moved, Claude Code filed under lab's node, demo's still: in the home, as read after the move (laterRead), and
  // in each group's apps' list)
  const filedIn = <T extends object>(got: T): T => {
    const t = got as { items?: Record<string, string> };
    if (!state.moved) return got;
    t.items = { ...t.items, [state.claude]: `group:${LAB}` };
    return laterRead(got, state.read);
  };
  await groupsHome(page, (home) => {
    state.claude = demoClaude(home).channel;
    home.merged = true;
    return filedIn(labStarts(home));
  });
  await listAppsAs(page, (got) => filedIn(readAt(state, got)));
  const asked = await listCalls(
    page,
    () => {
      state.moved = true;
      return {};
    },
    /^tree\./,
  );
  await open(page);
  const dialog = question(page);
  await expect(inGroup(page, GATHERER, CLAUDE)).toBeVisible();
  await dragOutside(page, row(page, CLAUDE), side(page).locator("#agents"), "At the list's top, its group kept");
  await expect
    .poll(() => asked)
    .toEqual([{ call: "tree.move", to: `group:${LAB}`, items: [state.claude], group: GATHERER, keep: true }]);
  await expect(dialog).toBeHidden();
  await expect(inGroup(page, GATHERER, CLAUDE)).toHaveCount(0); // out of demo's box
  await expect(row(page, CLAUDE)).toHaveAttribute("data-key", `${GATHERER}/${state.claude}`); // at the top, demo's still
  await expect(row(page, CLAUDE).locator(".guest-of")).toHaveText(GATHERER);
  await expect(side(page).locator("#agents .outside-drop")).toBeHidden();
});

test("in the home's one database, an actor on its own dropped on a group is placed there, on its own still", async ({
  page,
}) => {
  const state = { claude: "" };
  await groupsHome(page, (home) => {
    const demo = home.gatherers.find((x) => x.name === GATHERER)!;
    const claude = demoClaude(home);
    state.claude = claude.channel;
    home.gatherers.push({ ...demo, name: `self:${claude.channel}`, alone: true, agents: [claude] });
    demo.agents = demo.agents.filter((a) => a.channel !== claude.channel);
    home.merged = true;
    return home;
  });
  const asked = await listCalls(page, () => ({}), /^tree\./); // (placed in a group: nothing to answer)
  await open(page);
  const dialog = question(page);
  const lone = side(page).locator("#agents .gatherer.alone");
  await expect(lone.locator(".alone-head")).toHaveCount(0); // no "own context" head
  await expect(lone.locator(".agent", { hasText: CLAUDE })).toBeVisible();
  await expect(inGroup(page, GATHERER, CLAUDE)).toHaveCount(0);

  // dropped on a group: placed there, on its own still (no group changes on a drop)
  await drag(page, lone.locator(".agent", { hasText: CLAUDE }), groupRow(page, GATHERER));
  await expect
    .poll(() => asked)
    .toEqual([{ call: "tree.move", to: `group:${GATHERER}`, nodes: [`group:self:${state.claude}`] }]);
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

test("in the home's one database, an app in a folder dragged onto another group goes with it, carried at once in the list, keeping its group, its pane as it was", async ({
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
  );
  await open(page);
  await openWork(page); // what is in it shown
  await side(page).locator("#agents .agent.app-row", { hasText: "Shopping list" }).click(); // its pane open
  const frame = page.locator("#top-row .app-frame"); // (its pane's, above the actors': not an agent pane's, Chat's)
  await expect(frame).toHaveAttribute("src", new RegExp(`gatherer=${GATHERER}&instance=n1`));
  const dialog = question(page);
  await drag(page, side(page).locator("#agents .folder-line", { hasText: "Work" }), groupRow(page, LAB)); // at once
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
