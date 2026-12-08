// An app's own agent and its window between groups (apps/sidebar/panel/src/list/drag-rules.ts's withOwn; groups.py's `_own`): in the home's one
// database, an app's agent -- one it started, its role naming the app's window -- and that window go together, as a
// task does, whichever is dragged in the list: so a group's only one of its app goes with its own agent outside every
// group -- filed at the list's top, its start group's, each keeping its own group (step 35; with no start group among
// the home's groups, neither has anywhere there) -- or into a group that has one of its own, where it closes and its
// agent works with that one, its pane showing that one.
import type { Page } from "@playwright/test";
import { expect, oneProcess, test } from "./test";
import { CLAUDE, GATHERER, open } from "./home";
import { appsFoundAs, listAppsAs, listCalls } from "./list-calls";
import { dragNowhere, dragOutside, groupsHome, question, type Listed } from "./manage";
import { drag, side } from "./sidebar";

oneProcess(); // (hovers, drags and pulls across frames: e2e/test.ts)

const LAB = "lab";

type Agent = { channel: string; harness?: string; [k: string]: unknown };
type Group = { name: string; agents: Agent[]; [k: string]: unknown };

const row = (page: Page, text: string) => side(page).locator("#agents .agent", { hasText: text });
const groupRow = (page: Page, name: string) => side(page).locator("#agents .gatherer-row", { hasText: name });
const inGroup = (page: Page, name: string, text: string) =>
  side(page)
    .locator("#agents .gatherer", { has: side(page).locator(".gatherer-row", { hasText: name }) })
    .locator(".agent", { hasText: text });
const shopping = (page: Page) => side(page).locator("#agents .agent.app-row", { hasText: "Shopping list" });

// The server's home, merged, with a second group, `lab`: Claude Code is the Notepad's own agent (its role names "Shopping list", n1, which it
// started), the Notepad listed as its group's only one -- in demo, or, once `state.at` names it, that group; `lab` has
// a Notepad of its own, "Lab list" (n2), when `state.labHas`. `state.start`: the home's start group, the list's top
// (none of its groups, where not given); once `state.filed`, Claude Code and its window are filed under lab's node,
// each in its own group still (tree.move's `keep`), in each group's apps' list and in the home as read after the move:
// its `now` no earlier than the latest apps' list read (`state.read`; the home held still keeps its first read's), else
// the list would leave its tree for theirs (seen.ts's takeTree).
type Own = { at: string; claude: string; labHas: boolean; start?: string; filed?: boolean; read?: number };
const filedIn = <T>(state: Own, items: T): T =>
  state.filed ? ({ ...(items as object), [state.claude]: `group:${LAB}`, "app:n1": `group:${LAB}` } as T) : items;
async function ownApp(page: Page, state: Own) {
  await groupsHome(
    page,
    (home) => {
      const demo = home.gatherers.find((x) => x.name === GATHERER) as Group;
      const found = demo.agents.find((a) => a.harness === "claude")!;
      const claude = {
        ...found,
        role: JSON.stringify({ app: "notepad", key: state.labHas && state.at === LAB ? "n2" : "n1" }),
      };
      state.claude = claude.channel;
      demo.agents = demo.agents.map((a) => (a.channel === claude.channel ? claude : a));
      const lab: Group = { ...demo, name: LAB, agents: [] };
      if (state.at !== GATHERER) demo.agents = demo.agents.filter((a) => a.channel !== claude.channel);
      if (state.at === LAB) lab.agents = [claude];
      home.gatherers.push(lab);
      home.merged = true;
      if (state.start) home.start_group = state.start;
      else delete home.start_group;
      home.items = filedIn(state, home.items);
      if (state.filed) {
        home.app_groups = { ...(home.app_groups as object), n1: state.at };
        home.now = Math.max(home.now, state.read ?? 0);
      }
      // (and as Manage groups reads the open apps: the home's)
      const n1 = { id: "n1", app: "notepad", gatherer: state.at, folder: null, title: "Shopping list", name: "" };
      const n2 = { id: "n2", app: "notepad", gatherer: LAB, folder: null, title: "Lab list", name: "" };
      home.instances = {
        ...(state.labHas && state.at === LAB ? {} : { n1: { ...n1, attached: [claude.channel] } }),
        ...(state.labHas ? { n2: { ...n2, attached: state.at === LAB ? [claude.channel] : [] } } : {}),
      };
      return home;
    },
    (l: Listed) => ({ ...l, apps: l.apps.map((a) => (a.name === "notepad" ? { ...a, instances: "one" } : a)) }),
  );
  // the apps found (the page's, /api/apps) and a group's open (the list's, apps.list of its group): the Notepad of one
  // instance a group, n1 where it is now, n2 lab's own
  const listed = (got: Record<string, unknown> & { instances?: { id: string }[] }, g: string | null) => {
    got.apps = ((got.apps || []) as { name: string }[]).map((a) =>
      a.name === "notepad" ? { ...a, instances: "one" } : a,
    );
    const n1 = { id: "n1", app: "notepad", gatherer: g, folder: null, title: "Shopping list", data: {} };
    const n2 = { id: "n2", app: "notepad", gatherer: LAB, folder: null, title: "Lab list", data: {} };
    const mine = g === state.at && !(state.labHas && g === LAB) ? [n1] : [];
    got.instances = [...mine, ...(state.labHas && g === LAB ? [n2] : [])];
    got.attached = Object.fromEntries(
      got.instances.map((i: { id: string }) => [i.id, g === state.at ? [state.claude] : []]),
    );
    if (g !== null) {
      state.read = Math.max(state.read ?? 0, Number(got.now) || 0);
      got.items = filedIn(state, got.items);
    }
    return got;
  };
  await appsFoundAs(page, (got) => listed(got, null));
  await listAppsAs(page, (got, g) => listed(got, g));
}

test("in the home's one database, with no start group among its groups, an app's own agent has nowhere outside every group, nor its window: nothing asked", async ({
  page,
}) => {
  const state: Own = { at: GATHERER, claude: "", labHas: false };
  await ownApp(page, state);
  const asked = await listCalls(
    page,
    () => {
      throw new Error("not asked");
    },
    /^tree\./,
  );
  await open(page);
  await expect(inGroup(page, GATHERER, "Shopping list")).toBeVisible();
  await dragNowhere(page, row(page, CLAUDE), side(page).locator("#agents"), `${GATHERER}/${state.claude}`);
  await expect(question(page)).toHaveCount(0);
  await expect(inGroup(page, GATHERER, CLAUDE)).toBeVisible(); // in demo's box still, its window with it
  await expect(inGroup(page, GATHERER, "Shopping list")).toBeVisible();
  expect(asked).toEqual([]);
});

test("in the home's one database, an app's own agent dragged outside every group is filed at the list's top, its start group's, with its window, its group's only one: each keeping its group", async ({
  page,
}) => {
  const state: Own = { at: GATHERER, claude: "", labHas: false, start: LAB };
  await ownApp(page, state);
  const asked = await listCalls(
    page,
    () => {
      state.filed = true;
      return {};
    },
    /^tree\./,
  );
  await open(page);
  await expect(inGroup(page, GATHERER, "Shopping list")).toBeVisible();
  const dialog = question(page);
  await dragOutside(page, row(page, CLAUDE), side(page).locator("#agents"), "At the list's top, its group kept"); // at once, its window with it: not refused
  await expect
    .poll(() => asked)
    .toEqual([{ call: "tree.move", to: `group:${LAB}`, items: [state.claude, "app:n1"], group: GATHERER, keep: true }]);
  await expect(dialog).toBeHidden();
  await expect(inGroup(page, GATHERER, CLAUDE)).toHaveCount(0); // out of demo's box, at the list's top: demo's still
  await expect(row(page, CLAUDE)).toHaveAttribute("data-key", `${GATHERER}/${state.claude}`);
  await expect(row(page, CLAUDE).locator(".guest-of")).toHaveText(GATHERER);
  await expect(inGroup(page, GATHERER, "Shopping list")).toHaveCount(0); // its window listed with it
  await expect(shopping(page)).toBeVisible();
});

test("in the home's one database, an app's own agent dragged into a group with that app's own: its window closes for that one", async ({
  page,
}) => {
  const state: Own = { at: GATHERER, claude: "", labHas: true };
  await ownApp(page, state);
  const asked = await listCalls(
    page,
    () => {
      state.at = LAB;
      return {
        moved: { actors: [state.claude], apps: [], joined: { n1: "n2" }, from: GATHERER, to: LAB },
      };
    },
    /^tree\./,
  );
  await open(page);
  await side(page).locator("#agents .agent.app-row", { hasText: "Shopping list" }).click(); // its pane open
  const frame = page.locator("#top-row .app-frame"); // (its pane's, above the actors': not an agent pane's, Chat's)
  await expect(frame).toHaveAttribute("src", new RegExp(`gatherer=${GATHERER}&instance=n1`));
  const dialog = question(page);
  // its window dragged: at once, with its agent
  await drag(page, side(page).locator("#agents .agent.app-row", { hasText: "Shopping list" }), groupRow(page, LAB));
  await expect
    .poll(() => asked.at(-1))
    .toMatchObject({ call: "tree.move", to: `group:${LAB}`, items: expect.arrayContaining(["app:n1", state.claude]) });
  await expect(dialog).toBeHidden();
  await expect(frame).toHaveCount(1); // the same pane, showing lab's own
  await expect(frame).toHaveAttribute("src", new RegExp(`gatherer=${LAB}&instance=n2`));
});
