// A folder made outside every group is a group of its own, and a group dropped into another is a folder of it in Manage
// groups, placed in it in the list (apps/sidebar/panel/src/list/gatherer-folders.ts's nameGroup;
// apps/sidebar/panel/src/list/group-moves.ts's askMerge, Groups' features/groups/ask.ts's; groups.py's `make` and
// `merge`): the list head's folder button names a new group in place -- a folder at the list's top is a group, by the
// default rule -- and a group's row dragged onto another group is, in Manage groups, asked first, then merged into it;
// in the list, placed inside it at once, keeping its own group (step 35: the list's drags only refile).
import type { Page } from "@playwright/test";
import { expect, homeRouted, pageHomeRouted, test } from "./test";
import { CLAUDE, CODEX, GATHERER, open } from "./home";
import { listCalls } from "./list-calls";
import { appsTreeAs, treeNow, withViews, type ListViews } from "./list-tree";
import { closeManage, groupsCalls, groupsHome, manage, mgRow, question } from "./manage";
import { drag, side } from "./sidebar";

const LAB = "lab";
const LAB_ACTOR = "Lab notes";

type Agent = { channel: string; harness?: string; [k: string]: unknown };
type Group = { name: string; agents: Agent[]; [k: string]: unknown };

// The server's home on its one database, with a second group, `lab`, of one actor; `made` lists a new group, as the
// server does once it is made; `placed`, demo placed at lab's top, its own group still. Its tree so in the home and in
// each group's apps' list.
async function home(page: Page, state: { made: string | null; placed: boolean }) {
  const tree = (had: ListViews): Partial<ListViews> => ({
    places: state.placed ? { ...had.places, [GATHERER]: { in: LAB, folder: null } } : had.places,
    titles: state.made ? { ...had.titles, Paper_figures: state.made } : had.titles,
  });
  await groupsHome(page, (home) => {
    const demo = home.gatherers.find((x) => x.name === GATHERER) as Group;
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
    home.gatherers.push(lab);
    if (state.made) home.gatherers.push({ ...lab, name: "Paper_figures", agents: [] });
    withViews(home, tree);
    home.merged = true;
    return home;
  });
  await appsTreeAs(page, tree);
  return tree;
}

const groupRow = (page: Page, name: string) => side(page).locator("#agents .gatherer-row", { hasText: name });

test("a folder made at the list's top is a group of its own, named as typed", async ({ page }) => {
  const state = { made: null as string | null, placed: false };
  const tree = await home(page, state);
  let answer = () => {};
  const asked = await listCalls(
    page,
    async () => {
      await new Promise<void>((done) => (answer = done)); // held: the group's line shows meanwhile
      state.made = "Paper figures";
      return { made: "group:Paper_figures", ...(await treeNow(page, tree)) };
    },
    /^tree\./,
  );
  await open(page);
  const button = side(page).locator("#agents .aside-head .gf-new");
  await expect(button).toHaveAttribute("title", "New folder");
  await expect(side(page).locator(".aside-head").getByRole("button", { name: "+ New group" })).toHaveCount(0); // the button is it
  await button.click();
  const box = side(page).locator("#agents .folder-box");
  await expect(box).toHaveAttribute("placeholder", "Folder name");
  await expect(side(page).locator("#agents .gf-kind")).toHaveCount(0); // no "Folder only" switch: the list says nothing of groups
  await box.fill(GATHERER.toUpperCase()); // a group beside it has that name: refused, nothing asked
  await box.press("Enter");
  await expect(box).toHaveCount(0);
  await expect(side(page).locator("#agents .gf-line.making")).toHaveCount(0);
  await button.click();
  await box.fill("  Paper   figures ");
  await box.press("Enter");
  await expect(side(page).locator("#agents .gf-line.making")).toContainText("Paper figures");
  answer();
  await expect(groupRow(page, "Paper figures")).toBeVisible();
  await expect(side(page).locator("#agents .gf-line.making")).toHaveCount(0);
  expect(asked).toEqual([{ call: "tree.make", name: "Paper figures", kind: "group" }]);
  await expect(side(page).locator("#agents .gf-line")).toHaveCount(0); // no folder of groups made
});

test("a group dragged onto another: in Manage groups asked first, a folder of it; in the list placed inside it at once, its own group still", async ({
  page,
}) => {
  const state = { made: null as string | null, placed: false };
  const tree = await home(page, state);
  const calls = await groupsCalls(page, () => ({
    from: GATHERER,
    to: LAB,
    into: null,
    folder: GATHERER,
    actors: 2,
    before: { [GATHERER]: 2, [LAB]: 1 },
    apps: [],
  }));
  const asked = await listCalls(
    page,
    async () => {
      state.placed = true;
      return await treeNow(page, tree); // (the list's tree after it: demo inside lab)
    },
    /^tree\./,
  ); // the list's
  await open(page);
  const dialog = question(page);
  await expect(groupRow(page, GATHERER)).toHaveAttribute("data-carry", "");
  await manage(page); // in Manage groups: asked first
  await mgRow(page, GATHERER).dragTo(mgRow(page, LAB));
  await expect(dialog.locator("h3")).toHaveText(`Merge ${GATHERER} into ${LAB}?`);
  await expect(dialog.locator(".mv-line").first()).toHaveText(
    `${GATHERER} becomes a folder of ${LAB}, named ${GATHERER}, with everything in it.`,
  );
  await expect(dialog.locator(".mv-line").nth(1)).toHaveText(
    `Its 2 actors and the 1 actor of ${LAB} will share context with each other.`,
  );
  await dialog.getByRole("button", { name: "Cancel" }).click();
  expect(calls).toEqual([{ call: "tree.merge", node: `group:${GATHERER}`, into: `group:${LAB}`, plan: true }]); // asked
  expect(asked).toEqual([]); // nothing merged
  await closeManage(page);
  await expect(groupRow(page, GATHERER)).toBeVisible();

  await drag(page, groupRow(page, GATHERER), groupRow(page, LAB)); // in the list: placed there at once, no merge
  await expect
    .poll(() => asked.at(-1))
    .toEqual({ call: "tree.move", to: `group:${LAB}`, nodes: [`group:${GATHERER}`] });
  expect(asked.map((b) => b.call)).toEqual(["tree.move"]);
  expect(calls).toEqual([{ call: "tree.merge", node: `group:${GATHERER}`, into: `group:${LAB}`, plan: true }]);
  await expect(dialog).toBeHidden();
  const lab = side(page).locator("#agents > .gatherer", {
    has: side(page).locator(":scope > .gatherer-row", { hasText: LAB }),
  });
  const demo = lab.locator(".gatherer.nested", {
    has: side(page).locator(":scope > .gatherer-row", { hasText: GATHERER }),
  });
  await expect(demo).toBeVisible(); // inside lab, a group still: its own row, not a folder of lab's
  await expect(lab.locator(".folder-line", { hasText: GATHERER })).toHaveCount(0);
  await expect(side(page).locator("#agents > .gatherer > .gatherer-row", { hasText: GATHERER })).toHaveCount(0); // not at the top too
  for (const actor of [CLAUDE, CODEX]) await expect(demo.locator(".agent", { hasText: actor })).toBeVisible();
});

test("a group is not merged into itself, nor dragged at all with a database per gatherer", async ({ page }) => {
  const state = { made: null as string | null, placed: false };
  await home(page, state);
  const asked = await listCalls(
    page,
    () => {
      throw new Error("not asked");
    },
    /^tree\./,
  );
  await open(page);
  await drag(page, groupRow(page, GATHERER), side(page).locator("#agents .agent", { hasText: CLAUDE })); // its own actor
  await expect(question(page)).toHaveCount(0);
  expect(asked).toEqual([]);
  (await pageHomeRouted(page)).change.splice(0); // (the page's home as the server has it, from now)
  await homeRouted(page, (home) => {
    home.merged = false;
    return home;
  });
  await page.reload();
  await expect(groupRow(page, GATHERER)).not.toHaveAttribute("data-carry", "");
});
