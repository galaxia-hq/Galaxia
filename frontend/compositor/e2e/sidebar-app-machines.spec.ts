// (step 27.3) Where an app opens, picked in the Sidebar's "+": each app's line of the menu has the machine it opens on
// picked beside it -- This Mac first, then Settings -> Machines' -- where the home lists a machine besides its own, as
// the Agent line has (sidebar-starts.spec.ts). An app opened alone goes to apps.open with that machine and no folder
// (the home's are not there); one with an agent of its own carries the pick into its start box and on to apps.start.
import type { Page } from "@playwright/test";
import { GATHERER } from "./home";
import { openSidebar, side, sideBox, sideMenu, sidebarAs } from "./sidebar";
import { expect, oneProcess, test } from "./test";

oneProcess(); // (Esc in a popup of the Sidebar's, which closes it: e2e/test.ts)

type Home = Record<string, unknown>;
type Actor = Record<string, unknown> & { channel: string };
type Group = { name: string; agents: Actor[] };

const CLAUDE_CHANNEL = "5f0c2a2e-8d1b-4c7e-9a3f-1b2c3d4e5f60";

/** A home with `hs` running here, every actor of the test's group working in `cwd`, and machines `names` listed. */
function startable(cwd: string, hs: string[], names: string[]) {
  return (home: Home): Home => {
    for (const a of (home.gatherers as Group[]).find((g) => g.name === GATHERER)!.agents) a.cwd = cwd;
    home.harnesses = hs;
    const info = home.harness_info as Record<string, Record<string, unknown>>;
    for (const h of hs) info[h] = { ...info[h], runs: true };
    home.machines = names.map((name) => ({
      name,
      reach: name === "local" ? [] : ["ssh"],
      home: name === "local" ? "/h" : "~/.galaxia",
      state: "reachable",
      since: null,
      why: null,
      there: null,
    }));
    return home;
  };
}
/** The Agent line's machine drop-down, named "Machine" alone. */
const pick = (page: Page) => sideMenu(page).getByRole("combobox", { name: "Machine", exact: true });

test("the + menu's app lines (step 27.3): the machine picked beside each where the home lists another, the app opened or started there", async ({
  page,
}) => {
  const asked: Record<string, unknown>[] = [];
  await sidebarAs(page, {
    home: startable("/work/demo", ["claude"], ["local", "mac"]),
    answers: {
      "apps.open": (a) => {
        asked.push(a);
        return { id: "app-1" };
      },
      "apps.start": (a) => {
        asked.push(a);
        return { instance: { id: "app-2" }, session: { session_id: CLAUDE_CHANNEL, gatherer: GATHERER } };
      },
    },
  });
  await openSidebar(page);
  const row = side(page).locator("#agents .gatherer-row").first();
  await row.hover();
  await row.locator("button.new-actor").click();
  const line = sideMenu(page).getByRole("group", { name: "Notepad", exact: true });
  const where = line.getByRole("combobox", { name: "Notepad's machine", exact: true });
  await expect(where).toHaveValue("local");
  await expect(where.locator("option")).toHaveText(["This Mac", "mac"]);
  await expect(pick(page)).toHaveCount(1); // (the Agent line's drop-down is still the one named so)
  await expect(line.getByRole("combobox", { name: "Harness" })).toHaveCount(0); // (an app picks no harness)
  // on This Mac, as before: no machine named
  await line.getByRole("menuitem").click();
  await expect.poll(() => asked).toEqual([{ app: "notepad", group: GATHERER, folder: "/work/demo" }]);
  // on mac: no folder, the home's are not there
  await row.hover();
  await row.locator("button.new-actor").click();
  await where.selectOption("mac");
  await line.getByRole("menuitem").click();
  await expect.poll(() => asked.at(-1)).toEqual({ app: "notepad", group: GATHERER, machine: "mac" });
  // an app with an agent of its own: the machine picked on its line, then its box -- the app there, its agent here
  await row.hover();
  await row.locator("button.new-actor").click();
  const scribe = sideMenu(page).getByRole("group", { name: "Scribe…", exact: true });
  await scribe.getByRole("combobox", { name: "Scribe's machine", exact: true }).selectOption("mac");
  await scribe.getByRole("menuitem").click();
  const box = sideBox(page);
  await expect(box.locator(".head")).toHaveText("New Scribe · on mac");
  await box.locator("button.go").first().click();
  await expect
    .poll(() => asked.at(-1))
    .toEqual({ app: "scribe", group: GATHERER, cwd: "/work/demo", harness: "claude", machine: "mac" });
});

test("the list head's + app lines (step 31) keep the machine picked beside each: an app on its own opened or started there", async ({
  page,
}) => {
  const asked: Record<string, unknown>[] = [];
  await sidebarAs(page, {
    home: (h) => ({ ...startable("/work/demo", ["claude"], ["local", "mac"])(h), merged: true }),
    answers: {
      "apps.open": (a) => {
        asked.push(a);
        return { id: "app-3", gatherer: "self:app:app-3" };
      },
      "apps.start": (a) => {
        asked.push(a);
        const own = `self:${CLAUDE_CHANNEL}`;
        return { instance: { id: "app-4", gatherer: own }, session: { session_id: CLAUDE_CHANNEL, gatherer: own } };
      },
    },
  });
  await openSidebar(page);
  const plus = side(page).locator(".aside-head button.alone-new");
  await plus.click();
  const line = sideMenu(page).getByRole("group", { name: "Notepad", exact: true });
  const where = line.getByRole("combobox", { name: "Notepad's machine", exact: true });
  await expect(where.locator("option")).toHaveText(["This Mac", "mac"]); // as a group's "+" has it
  await where.selectOption("mac");
  await line.getByRole("menuitem").click();
  // on its own, on mac: no folder there
  await expect.poll(() => asked.at(-1)).toEqual({ app: "notepad", group: GATHERER, machine: "mac", alone: true });
  await plus.click();
  const scribe = sideMenu(page).getByRole("group", { name: "Scribe…", exact: true });
  await scribe.getByRole("combobox", { name: "Scribe's machine", exact: true }).selectOption("mac");
  await scribe.getByRole("menuitem").click();
  const box = sideBox(page);
  await expect(box.locator(".head")).toHaveText("New Scribe on its own · on mac");
  await box.locator("button.go").first().click();
  await expect
    .poll(() => asked.at(-1))
    .toEqual({ app: "scribe", group: GATHERER, cwd: "/work/demo", harness: "claude", machine: "mac", alone: true });
});
