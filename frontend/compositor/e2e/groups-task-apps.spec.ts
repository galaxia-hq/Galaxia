// A task moved to another group with its app (05-group-moves.js; groups.py): the list never shows it in both. The list
// knows each group's apps from apps.list, read apart from the home -- so after a move, the home has the task in its new
// group while the old group's apps, as last read, still hold its app: drawn there on its own, a second row, until that
// group's apps are read again. The home says which group each open app is in now (`app_groups`), and the list takes
// that over what it read before.
import type { Page } from "@playwright/test";
import {
  appsListedAs,
  expect,
  homeRouted,
  isPageOwn,
  oneProcess,
  pageRouted,
  streamsAsRequests,
  test,
  type CallGo,
} from "./test";
import { CLAUDE, GATHERER, open } from "./home";
import { listCalls } from "./list-calls";
import { panelRouted } from "./panel-as";
import { drag, side } from "./sidebar";

oneProcess(); // (hovers, drags and pulls across frames: e2e/test.ts)

const LAB = "lab";
const APP = "Shopping list";

type Agent = { channel: string; harness?: string; [k: string]: unknown };
type Group = { name: string; agents: Agent[]; [k: string]: unknown };

const inGroup = (page: Page, name: string) =>
  side(page).locator("#agents .gatherer", { has: side(page).locator(".gatherer-row", { hasText: name }) });

// The server's home, merged, with a second group, lab: in demo, Claude Code and a Notepad ("Shopping list", n1, of many
// instances) one task -- until `state.moved`, then lab's. Each group's apps read as the server has them then: demo's,
// after the move, held back until `state.held` is settled.
async function taskWithApp(page: Page, state: { moved: boolean; claude: string; held: Promise<void> }) {
  const task = () => ({ tasks: [{ id: 1, name: "" }], tasked: { [state.claude]: 1, "app:n1": 1 } });
  await homeRouted(page, (home) => {
    const demo = home.gatherers.find((x: Group) => x.name === GATHERER) as Group;
    const claude = demo.agents.find((a) => a.harness === "claude")!;
    state.claude = claude.channel;
    const lab: Group = { ...demo, name: LAB, agents: [] };
    if (state.moved) {
      lab.agents = [claude];
      demo.agents = demo.agents.filter((a) => a.channel !== claude.channel);
    }
    home.gatherers.push(lab);
    home.merged = true;
    home.tasks = { [state.moved ? LAB : GATHERER]: task() };
    home.app_groups = { n1: state.moved ? LAB : GATHERER };
    return home;
  });
  const listed = (got: Record<string, unknown>, g: string | null) => {
    got.apps = ((got.apps || []) as { name: string }[]).map((a) =>
      a.name === "notepad" ? { ...a, instances: "many" } : a,
    );
    const at = state.moved ? LAB : GATHERER;
    got.instances = g === at ? [{ id: "n1", app: "notepad", gatherer: at, folder: null, title: APP, data: {} }] : [];
    got.attached = g === at ? { n1: [state.claude] } : {};
    got.tasks = g === at ? task() : { tasks: [], tasked: {} };
    return got;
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
  await streamsAsRequests(page);
  await page.route("**/api/stream*", (route) => route.abort());
  return list;
}

test("in the home's one database, a task moved with its app is never listed in both groups", async ({ page }) => {
  let release = () => {};
  const state = { moved: false, claude: "", held: new Promise<void>((done) => (release = done)) };
  const list = await taskWithApp(page, state);
  const asked = await listCalls(
    page,
    () => {
      state.moved = true;
      return { moved: { actors: [state.claude], apps: ["n1"], from: GATHERER, to: LAB }, folders: {}, tasks: {} };
    },
    /^groups\./,
  );
  await open(page);
  const demoTask = inGroup(page, GATHERER).locator(".agent.task", { hasText: CLAUDE });
  await expect(demoTask.locator(".t-app")).toHaveCount(1); // the Notepad in it
  const rows = side(page).locator("#agents .agent", { hasText: new RegExp(`${CLAUDE}|${APP}`) });
  await expect(rows).toHaveCount(1);

  // (lab's apps as the list reads them since the move: the Sidebar's apps.list of it answered)
  const labRead = new Promise<void>((read) =>
    list.replies.push((call, args, value) => {
      if (call === "apps.list" && args.group === LAB && state.moved) read();
      return value;
    }),
  );
  await drag(page, demoTask, side(page).locator("#agents .gatherer-row", { hasText: LAB })); // in the list: at once
  await labRead; // lab's apps read since the move, demo's not yet: the list drawn for it
  expect(asked[0]).toMatchObject({ call: "groups.move", group: GATHERER, to: LAB });
  await page.waitForTimeout(200);
  expect(await rows.count()).toBe(1); // not its task in lab and its app alone in demo

  release();
  const labTask = inGroup(page, LAB).locator(".agent.task", { hasText: CLAUDE });
  await expect(labTask.locator(".t-app")).toHaveCount(1); // its app with it
  await expect(inGroup(page, GATHERER).locator(".agent", { hasText: new RegExp(`${CLAUDE}|${APP}`) })).toHaveCount(0);
  expect(await rows.count()).toBe(1);
});
