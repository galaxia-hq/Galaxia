// An app's own agent and its window between groups (features/list/drag-rules.ts's withOwn; groups.py's `_own`): in the home's one
// database, an app's agent -- one it started, its role naming the app's window -- and that window go together, as a
// task does, whichever is dragged: so a group's only one of its app goes with its own agent, outside every group, or
// into a group that has one of its own, where it closes and its agent works with that one, its pane showing that one.
import type { Page } from "@playwright/test";
import { expect, oneProcess, test } from "./test";
import { CLAUDE, GATHERER, open } from "./home";
import { listAppsAs, listCalls } from "./list-calls";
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
import { side } from "./sidebar";

oneProcess(); // (hovers, drags and pulls across frames: e2e/test.ts)

const LAB = "lab";

type Agent = { channel: string; harness?: string; [k: string]: unknown };
type Group = { name: string; agents: Agent[]; [k: string]: unknown };

const row = (page: Page, text: string) => side(page).locator("#agents .agent", { hasText: text });
const groupRow = (page: Page, name: string) => side(page).locator("#agents .gatherer-row", { hasText: name });

// The server's home, merged, with a second group, `lab`: Claude Code is the Notepad's own agent (its role names "Shopping list", n1, which it
// started), the Notepad listed as its group's only one -- in demo, or, once `state.at` names it, that group; `lab` has
// a Notepad of its own, "Lab list" (n2), when `state.labHas`
async function ownApp(page: Page, state: { at: string; claude: string; labHas: boolean; alone: boolean }) {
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
      if (state.alone) home.gatherers.push({ ...demo, name: state.at, alone: true, agents: [claude] });
      home.gatherers.push(lab);
      home.merged = true;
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
    return got;
  };
  await page.route(/\/api\/apps$/, async (route) => {
    await route.fulfill({ json: listed(await (await route.fetch()).json(), null) });
  });
  await listAppsAs(page, (got, g) => listed(got, g));
}

test("in the home's one database, an app's own agent dragged outside every group takes its window, its group's only one", async ({
  page,
}) => {
  const state = { at: GATHERER, claude: "", labHas: false, alone: false };
  await ownApp(page, state);
  const asked = await listCalls(
    page,
    () => {
      Object.assign(state, { at: `self:${state.claude}`, alone: true });
      return {
        alone: { group: `self:${state.claude}`, actors: [state.claude], apps: ["n1"], from: GATHERER },
        folders: {},
        tasks: {},
      };
    },
    /^groups\./,
  );
  const calls = await groupsCalls(page);
  await open(page);
  await expect(side(page).locator("#agents .agent.app-row", { hasText: "Shopping list" })).toBeVisible();
  const dialog = question(page);
  await manage(page); // in Manage groups: asked first, saying its window goes with it
  await dragOutside(page, mgRow(page, CLAUDE), panel(page), "Outside every group: on its own"); // its window with it: not refused
  await expect(dialog.locator(".mv-line").nth(1)).toHaveText("The app Notepad (Shopping list) goes with it.");
  await dialog.getByRole("button", { name: "Cancel" }).click();
  expect(calls).toEqual([]); // asked, nothing done
  await closeManage(page);
  await dragOutside(page, row(page, CLAUDE), side(page).locator("#agents"), "Outside every group: on its own"); // in the list: at once
  await expect.poll(() => asked).toEqual([{ call: "groups.alone", group: GATHERER, channel: state.claude }]);
  await expect(dialog).toBeHidden();
  const lone = side(page).locator("#agents .gatherer.alone");
  await expect(lone.locator(".agent", { hasText: CLAUDE })).toBeVisible();
  await expect(lone.locator(".agent.app-row", { hasText: "Shopping list" })).toBeVisible(); // listed with it
});

test("in the home's one database, an app's own agent dragged into a group with that app's own: its window closes for that one", async ({
  page,
}) => {
  const state = { at: GATHERER, claude: "", labHas: true, alone: false };
  await ownApp(page, state);
  const calls = await groupsCalls(page, () => ({
    actors: [state.claude],
    apps: [{ id: "n1", app: "notepad", title: "Shopping list", joins: { id: "n2", title: "Lab list" } }],
    from: GATHERER,
    to: LAB,
    folder: null,
    before: {},
    after: {},
  }));
  const asked = await listCalls(
    page,
    () => {
      state.at = LAB;
      return {
        moved: { actors: [state.claude], apps: [], joined: { n1: "n2" }, from: GATHERER, to: LAB },
        folders: {},
        tasks: {},
      };
    },
    /^groups\./,
  ); // the list's
  await open(page);
  await side(page).locator("#agents .agent.app-row", { hasText: "Shopping list" }).click(); // its pane open
  const frame = page.locator("#top-row .app-frame"); // (its pane's, above the actors': not an agent pane's, Chat's)
  await expect(frame).toHaveAttribute("src", new RegExp(`gatherer=${GATHERER}&instance=n1`));
  const dialog = question(page);
  await manage(page); // in Manage groups, its agent dragged: asked first, saying its window closes for lab's own
  await mgRow(page, CLAUDE).dragTo(mgRow(page, LAB));
  await expect(dialog.locator("h3")).toHaveText(`Move to the ${LAB} group?`);
  await expect(dialog.locator(".mv-line").last()).toHaveText(
    `Its Notepad (Shopping list) closes because the ${LAB} group has its own. It will use that one.`,
  );
  expect(calls).toEqual([
    { call: "groups.move_plan", group: GATHERER, to: LAB, channels: expect.arrayContaining(["app:n1", state.claude]) },
  ]);
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await closeManage(page);
  // in the list, its window dragged: at once, with its agent
  await side(page).locator("#agents .agent.app-row", { hasText: "Shopping list" }).dragTo(groupRow(page, LAB));
  await expect
    .poll(() => asked.at(-1))
    .toMatchObject({ call: "groups.move", to: LAB, channels: expect.arrayContaining(["app:n1", state.claude]) });
  await expect(dialog).toBeHidden();
  await expect(frame).toHaveCount(1); // the same pane, showing lab's own
  await expect(frame).toHaveAttribute("src", new RegExp(`gatherer=${LAB}&instance=n2`));
});
