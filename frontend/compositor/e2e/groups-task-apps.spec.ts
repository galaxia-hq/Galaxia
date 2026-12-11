// A task moved to another group with its app (Manage groups' Folders: a folder's "Put everything in it in X…", asked
// first, tree.set_group's `move`; groups.py): the list never shows it in both. The list
// knows each group's apps from apps.list, read apart from the home -- so after a move, the home has the task in its new
// group while the old group's apps, as last read, still hold its app: drawn there on its own, a second row, until that
// group's apps are read again. The home says which group each open app is in now (`app_groups`), and the list takes
// that over what it read before.
import type { Page } from "@playwright/test";
import { appsListedAs, type CallGo, expect, homeStill, isPageOwn, oneProcess, pageRouted, test } from "./test";
import { CLAUDE, GATHERER, open } from "./home";
import { groupFolder } from "./folder-tree";
import { closeManage, groupsCalls, groupsHome, manage, panel, question } from "./manage";
import { withViews } from "./list-tree";
import { panelRouted } from "./panel-as";
import { side } from "./sidebar";

oneProcess(); // (hovers and menus across frames: e2e/test.ts)

const LAB = "lab";
const APP = "Shopping list";

type Agent = { channel: string; harness?: string; [k: string]: unknown };
type Group = { name: string; agents: Agent[]; [k: string]: unknown };

// The server's home, merged, with a second group, lab: in demo, Claude Code and a Notepad ("Shopping list", n1, of many
// instances) one task, in demo's folder -- until `state.moved`, when everything in that folder is lab's (its setting
// lab's too). Each group's apps read as the server has them then: demo's, after the move, held back until `state.held`
// is settled.
async function taskWithApp(page: Page, state: { moved: boolean; claude: string; held: Promise<void> }) {
  const tasks = { tasks: { tasks: [{ id: 1, name: "" }], tasked: () => ({ [state.claude]: 1, "app:n1": 1 }) } };
  const withTask = <T>(got: T): T => {
    withViews(got, { tasks: { tasks: tasks.tasks.tasks, tasked: tasks.tasks.tasked() } });
    const t = got as { nodes?: { id: string; group?: string }[] };
    if (state.moved) t.nodes = (t.nodes || []).map((n) => (n.group === GATHERER ? { ...n, group: LAB } : n));
    return got;
  };
  // (the page's home, the list's and Manage groups': groupsHome)
  await groupsHome(page, (home) => {
    const demo = home.gatherers.find((x) => x.name === GATHERER) as Group;
    const claude = demo.agents.find((a) => a.harness === "claude")!;
    state.claude = claude.channel;
    const lab: Group = { ...demo, name: LAB, agents: [] };
    delete lab.became; // (demo's own folder: not lab's)
    if (state.moved) {
      lab.agents = demo.agents;
      demo.agents = [];
    }
    home.gatherers.push(lab);
    home.merged = true;
    const at = state.moved ? LAB : GATHERER;
    home.app_groups = { n1: at };
    // (and open in it, its agent attached, as the home lists its open instances: what the list takes its apps from)
    home.instances = {
      n1: {
        id: "n1",
        app: "notepad",
        gatherer: at,
        folder: null,
        title: APP,
        data: {},
        name: "",
        attached: [claude.channel],
      },
    };
    return withTask(home);
  });
  const listed = (got: Record<string, unknown>, g: string | null) => {
    got.apps = ((got.apps || []) as { name: string }[]).map((a) =>
      a.name === "notepad" ? { ...a, instances: "many" } : a,
    );
    const at = state.moved ? LAB : GATHERER;
    got.instances = g === at ? [{ id: "n1", app: "notepad", gatherer: at, folder: null, title: APP, data: {} }] : [];
    got.attached = g === at ? { n1: [state.claude] } : {};
    return g === null ? got : withTask(got); // (a group's: with the list's tree)
  };
  // as the page reads them (apps.list, of a group or of none, on its own connection) ...
  const slow = (call: string, args: Record<string, unknown>, go: CallGo) => {
    if (call !== "apps.list" || args.group !== GATHERER || !state.moved) return false;
    void state.held.then(() => go.pass()); // the old group's, slow to come
    return true;
  };
  (await pageRouted(page)).calls.push((call, args, go, url) => isPageOwn(url) && slow(call, args, go));
  await appsListedAs(page, (got, g) => listed(got, g ?? null));
  // ... and as the list does (the Sidebar's apps.list, of a group or of none: the apps found)
  const list = await panelRouted(page, "sidebar");
  list.takers.push(slow);
  list.replies.push((call, args, value) =>
    call === "apps.list" && value && typeof value === "object"
      ? listed(structuredClone(value) as Record<string, unknown>, typeof args.group === "string" ? args.group : null)
      : value,
  );
  await homeStill(page);
}

test("in the home's one database, a task moved with its app to another group is never listed in both groups", async ({
  page,
}) => {
  let release = () => {};
  const state = { moved: false, claude: "", held: new Promise<void>((done) => (release = done)) };
  await taskWithApp(page, state);
  const own = await groupFolder(page); // (demo's folder)
  const asked = await groupsCalls(page, (c) => {
    if (c.plan) return { plans: [{ from: GATHERER, to: LAB, actors: [state.claude, "app:n1"] }] };
    state.moved = true;
    return { set: { node: c.node, group: LAB }, moved: [state.claude, "app:n1"] };
  });
  await open(page);
  const task = (g: string) => side(page).locator(`#agents .agent.task[data-key="${g}/task:1"]`);
  await expect(task(GATHERER).locator(".app-face")).toHaveCount(1); // the Notepad in it: its face the task's
  const rows = side(page).locator("#agents .agent:not([data-of-app])", { hasText: new RegExp(`${CLAUDE}|${APP}`) });
  await expect(rows).toHaveCount(1);

  // everything in demo's folder put in lab: in Manage groups' Folders, its "Put everything in it in…", asked first
  await manage(page);
  await panel(page).locator(`.mg-folders-part .mg-row.folder[data-key="f:${own}"] select.mg-put`).selectOption(LAB);
  await expect(question(page).locator("h3")).toHaveText(`Put everything in ${GATHERER} in ${LAB}?`);
  await question(page).locator("button[type=submit]").click();
  await expect(question(page)).toHaveCount(0);
  await closeManage(page);
  await expect(task(LAB)).toBeVisible(); // the home read since the move: the task lab's -- demo's apps, as last read
  // (and held back since), still holding its app
  expect(asked).toEqual([
    { call: "tree.set_group", node: `folder:${own}`, group: LAB, move: true, plan: true },
    { call: "tree.set_group", node: `folder:${own}`, group: LAB, move: true },
  ]);
  await expect(task(LAB).locator(".app-face")).toHaveCount(1); // its app with it
  await page.waitForTimeout(200);
  expect(await rows.count()).toBe(1); // not its task in lab and its app alone in demo

  release(); // demo's apps read again, as the server has them: n1 lab's
  await expect(task(LAB).locator(".app-face")).toHaveCount(1);
  await expect(side(page).locator(`#agents .agent[data-key^="${GATHERER}/"]`)).toHaveCount(0);
  expect(await rows.count()).toBe(1);
});
