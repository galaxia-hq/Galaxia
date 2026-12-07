// (step 27.3) Where an app opens, picked in the Sidebar's "+": each app's line of the menu has the machine it opens on
// picked beside it -- This Mac first, then Settings -> Machines' -- where the home lists a machine besides its own, as
// the Agent line has (sidebar-starts.spec.ts). An app opened alone goes to apps.open with that machine and no folder
// (the home's are not there); one with an agent of its own carries the pick into its start box and on to apps.start.
// (32.4a) An app with a panel -- Notepad's, Scribe's -- is offered only where the platform runs: this server and its full
// clients ("mac", a client of this home), never a backend-only client ("vm", reached by the server).
import { GATHERER } from "./home";
import { openSidebar, side, sideBox, sideMenu, sidebarAs } from "./sidebar";
import { CLAUDE_CHANNEL, machine, pick, startable } from "./sidebar-starts-kit";
import { expect, oneProcess, test } from "./test";

oneProcess(); // (Esc in a popup of the Sidebar's, which closes it: e2e/test.ts)

test("the + menu's app lines (step 27.3): the machine picked beside each where the home lists another, the app opened or started there", async ({
  page,
}) => {
  const asked: Record<string, unknown>[] = [];
  await sidebarAs(page, {
    home: startable("/work/demo", ["claude"], (home) => {
      home.machines = [machine("local"), { ...machine("mac"), client: true }, machine("vm")];
    }),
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
  await expect(pick(page, "Machine")).toHaveCount(1); // (the Agent line's drop-down is still the one named so)
  await expect(line.getByRole("combobox", { name: "Harness" })).toHaveCount(0); // (an app picks no harness)
  // on This Mac, as before: no machine named
  await line.getByRole("menuitem").click();
  await expect.poll(() => asked).toEqual([{ app: "notepad", group: GATHERER, folder: "/work/demo" }]);
  // on mac, a full client: (32.4c) Notepad works in a folder (per-folder), so the one an agent there would -- ~/<its
  // last part>, made there by the platform -- never the home's
  await row.hover();
  await row.locator("button.new-actor").click();
  await where.selectOption("mac");
  await line.getByRole("menuitem").click();
  await expect.poll(() => asked.at(-1)).toEqual({ app: "notepad", group: GATHERER, folder: "~/demo", machine: "mac" });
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
    home: (h) => ({
      ...startable("/work/demo", ["claude"], (home) => {
        home.machines = [machine("local"), { ...machine("mac"), client: true }, machine("vm")];
      })(h),
      merged: true,
    }),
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
  // on its own, on mac: (32.4c) the folder an agent there would work in
  await expect
    .poll(() => asked.at(-1))
    .toEqual({ app: "notepad", group: GATHERER, folder: "~/demo", machine: "mac", alone: true });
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
