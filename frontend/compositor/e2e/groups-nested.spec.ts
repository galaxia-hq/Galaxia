// Groups inside another group's folder (apps/sidebar/panel/src/list/groups.ts's placeOf; Groups' groups/model/rows.ts
// and ask.ts's askMergeInto; groups.py's `place`, `merge`): the list says nothing of groups -- a group placed in a
// folder is drawn there as a folder is, an actor on its own there as any actor, with no switch of theirs; a group
// dropped in another's folder is placed there, keeping its own group (step 35: the list's drags only refile). Manage
// groups lists the groups alone (step 35), with no folders, actors or switches: each one's actors and apps counted and
// where its folder sits, a new group named at its head, a group renamed in its row, and one placed in another's folder
// merged into it -- a folder of it where it was, shown open in the list.
import type { Page } from "@playwright/test";
import { expect, homeRouted, homeStill, test } from "./test";
import { CLAUDE, GATHERER, open } from "./home";
import { listCalls } from "./list-calls";
import { appsTreeAs, listFrom, withViews, type ListViews, treeNow } from "./list-tree";
import { groupsCalls, groupsHome, manage, mgRow, panel, question, type Asked } from "./manage";
import { drag, side } from "./sidebar";

const LAB = "lab";
const LAB_ACTOR = "Lab notes: read every paper on the reading list, sum each one up, and file the summaries by topic";
const LAB_TITLE = "Reading group: every paper on the list, summed up and filed by topic, for the lab's weekly meeting";
const LAB_CHANNEL = "1ab00000-0000-4000-8000-0000000000a1";
const ALONE_ACTOR = "Reads alone";
const WORK = 51; // demo's folder
const ALONE = "self:a1000000-0000-4000-8000-0000000000a2";

type Agent = { channel: string; harness?: string; [k: string]: unknown };
type Group = { name: string; agents: Agent[]; [k: string]: unknown };

// The home on its one database: demo, with a folder Work holding its Claude actor; lab, of one actor; an actor on its
// own. `places`: where lab and the actor on its own are placed, as the server says; `titles`, the groups' titles given.
// Its tree so in the home and in each group's apps' list.
async function home(
  page: Page,
  places: Record<string, { in: string; folder: number | null }>,
  titles: Record<string, string> = {},
) {
  let claudeActor = ""; // (demo's Claude actor's channel, as the home lists it)
  const tree = (had: ListViews): Partial<ListViews> => ({
    folders: {
      ...had.folders,
      [GATHERER]: {
        folders: [{ id: WORK, parent: null, name: "Work", closed: null }],
        filed: { [claudeActor]: WORK },
      },
    },
    places,
    titles: { ...had.titles, ...titles },
  });
  await groupsHome(page, (home) => {
    const demo = home.gatherers.find((x) => x.name === GATHERER) as Group;
    const codex = demo.agents.find((a) => a.harness === "codex")!;
    claudeActor = demo.agents.find((a) => a.harness !== "codex")!.channel;
    const one = (channel: string, said: string) => ({
      ...codex,
      channel,
      session: null,
      status: "idle",
      last_user_message: said,
      name: null,
    });
    home.gatherers.push({ ...demo, name: LAB, agents: [one(LAB_CHANNEL, LAB_ACTOR)] });
    home.gatherers.push({ ...demo, name: ALONE, alone: true, agents: [one(ALONE.slice(5), ALONE_ACTOR)] });
    withViews(home, tree);
    home.merged = true;
    return home;
  });
  await appsTreeAs(page, tree);
  return tree;
}

const groupRow = (page: Page, name: string) => side(page).locator("#agents .gatherer-row", { hasText: name });
const workLine = (page: Page) => side(page).locator("#agents .folder-line", { hasText: "Work" });
const demoBox = (page: Page) =>
  side(page).locator("#agents > .gatherer", {
    has: side(page).locator(":scope > .gatherer-row", { hasText: GATHERER }),
  });

// the list's changes of the tree (tree.*) answered here: each kept, as {call, ...its arguments}
const answering = (
  page: Page,
  json: (c: Record<string, unknown>) => Record<string, unknown> | Promise<Record<string, unknown>>,
) => listCalls(page, json, /^tree\./);

test("a group and an actor on its own placed in a folder are drawn there, unmarked, with no group buttons", async ({
  page,
}) => {
  await home(page, { [LAB]: { in: GATHERER, folder: WORK }, [ALONE]: { in: GATHERER, folder: WORK } });
  await open(page);
  await workLine(page).locator(".fname").click(); // folded at first: opened, to show what is in it
  const work = demoBox(page).locator(".f-kids").first();
  await expect(work.locator(".gatherer.nested .gatherer-row", { hasText: LAB })).toBeVisible();
  await expect(work.locator(".agent", { hasText: LAB_ACTOR })).toBeVisible();
  await expect(work.locator(".agent", { hasText: ALONE_ACTOR })).toBeVisible();
  await expect(work.locator(".agent", { hasText: CLAUDE })).toBeVisible(); // demo's own, beside them
  await expect(side(page).locator("#agents > .gatherer > .gatherer-row", { hasText: LAB })).toHaveCount(0); // not at the top too
  await expect(side(page).locator("#agents .agent", { hasText: ALONE_ACTOR })).toHaveCount(1);
  // nothing of groups in the list: no marks, no switches on a folder, a nested group or an actor
  await expect(side(page).locator("#agents :is(.g-mark, .alone-mark, .group-btn, .act.own, .act.above)")).toHaveCount(
    0,
  );
  await workLine(page).hover();
  await expect(workLine(page).locator(".f-acts button[aria-label*='group of its own']")).toHaveCount(0);
});

test("the list's head makes a folder, with no Folder only switch: at the top, a group by the default rule", async ({
  page,
}) => {
  await home(page, {});
  await open(page);
  const button = side(page).locator("#agents .aside-head .gf-new");
  await expect(button).toHaveAttribute("title", "New folder");
  await button.click();
  await expect(side(page).locator("#agents .folder-box")).toHaveAttribute("placeholder", "Folder name");
  await expect(side(page).locator("#agents .gf-kind")).toHaveCount(0);
});

test("a group dropped on another's folder in the list is placed there at once, keeping its own group", async ({
  page,
}) => {
  const places: Record<string, { in: string; folder: number | null }> = {};
  const tree = await home(page, places);
  const asked = await answering(page, async () => {
    places[LAB] = { in: GATHERER, folder: WORK }; // (as the server lists it after)
    return await treeNow(page, tree); // (the list's tree after it)
  });
  await open(page);
  await drag(page, groupRow(page, LAB), workLine(page));
  await expect.poll(() => asked).toEqual([{ call: "tree.move", to: `folder:${WORK}`, nodes: [`group:${LAB}`] }]); // no plan, no question
  await expect(question(page)).toHaveCount(0);
  const work = demoBox(page).locator(".f-kids").first(); // opened, to show where it went
  await expect(work.locator(".gatherer.nested .gatherer-row", { hasText: LAB })).toBeVisible(); // a group still
  await expect(work.locator(".agent", { hasText: LAB_ACTOR })).toBeVisible();
  await expect(side(page).locator("#agents > .gatherer > .gatherer-row", { hasText: LAB })).toHaveCount(0); // not at the top too
});

test("Manage groups lists the groups alone: each one's actors counted, where its folder sits; no folders, actors or switches", async ({
  page,
}) => {
  await home(
    page,
    { [LAB]: { in: GATHERER, folder: WORK }, [ALONE]: { in: GATHERER, folder: WORK } },
    { [LAB]: LAB_TITLE },
  );
  await open(page);
  await manage(page);
  // a row for each group, by its title -- none for the actor on its own -- and nothing else
  await expect(panel(page).locator(".mg-row")).toHaveCount(2);
  await expect(panel(page).locator(".mg-row.group .mg-name > b")).toHaveText([GATHERER, LAB_TITLE]);
  await expect(panel(page).locator(":is(.mg-switch, .mg-opt, .mg-fold, .outside-drop)")).toHaveCount(0);
  const demo = mgRow(page, GATHERER),
    lab = mgRow(page, LAB_TITLE);
  await expect(demo.locator(".mg-n")).toHaveText("2 actors");
  await expect(lab.locator(".mg-n")).toHaveText("1 actor");
  await expect(demo.locator(".mg-where")).toHaveCount(0); // at the list's top
  await expect(lab.locator(".mg-where")).toHaveText(`in ${GATHERER} / Work`); // placed in demo's folder
  // each row's "Merge into…" inside the panel, whatever the length of its title: none pushed past its edge
  const edge = (await panel(page).boundingBox())!;
  for (const b of await panel(page).locator(".mg-merge").all()) {
    const box = (await b.boundingBox())!;
    expect(box.x + box.width).toBeLessThanOrEqual(edge.x + edge.width);
  }
});

test("Manage groups: a group placed in another's folder, merged into it, becomes a folder where it was, shown open in the list", async ({
  page,
}) => {
  await home(page, { [LAB]: { in: GATHERER, folder: WORK } });
  const asked = await groupsCalls(page, (c: Asked) =>
    c.plan
      ? { merge: { from: LAB, to: GATHERER, into: WORK, folder: LAB, actors: 1, before: {}, apps: [] } }
      : { merged: { group: GATHERER, folder: 60, name: LAB, actors: [LAB_CHANNEL], apps: [], joined: {}, from: LAB } },
  );
  await open(page);
  const fold = workLine(page).locator(".fbtn");
  await expect(fold).toHaveAttribute("aria-expanded", "false"); // folded at first
  await manage(page);
  await mgRow(page, LAB).locator("select.mg-merge").selectOption(GATHERER);
  const dialog = question(page);
  await expect(dialog.locator("h3")).toHaveText(`Merge ${LAB} into ${GATHERER}?`);
  await expect(dialog.locator(".mv-line", { hasText: /^In the list,/ })).toHaveText(
    `In the list, ${LAB} becomes a folder of ${GATHERER}, named ${LAB}, with everything in it, in Work, where it ` +
      "was. Each actor stays where it is filed in it.",
  );
  await dialog.getByRole("button", { name: "Merge" }).click();
  await expect(dialog).toBeHidden();
  expect(asked).toEqual([
    { call: "tree.regroup", to: GATHERER, from_group: LAB, plan: true },
    { call: "tree.regroup", to: GATHERER, from_group: LAB },
  ]);
  await expect(fold).toHaveAttribute("aria-expanded", "true"); // shown open in the list, where it went
});

test("a group whose actors are long idle stays in view once something is moved into it", async ({ page }) => {
  let moved = false;
  // the home as given here only: the stream's own, without the long-idle group, held back (as home() does)
  await homeStill(page);
  await homeRouted(page, (home) => {
    const demo = home.gatherers.find((x: Group) => x.name === GATHERER) as Group;
    const codex = demo.agents.find((a) => a.harness === "codex")!;
    const idle = home.now - 30 * 86400; // its actors' last work: a month ago
    home.gatherers.push({
      ...demo,
      name: LAB,
      last: idle,
      changed: moved ? home.now - 60 : undefined, // an actor, or a folder, moved in a minute ago (data.py's `changed`);
      // else none, whatever the group it is made from says (the home's one log: its folders' records give it one)
      agents: [{ ...codex, channel: "1ab00000-0000-4000-8000-0000000000a1", last: idle, status: "idle" }],
    });
    home.merged = true;
    return home;
  });
  await open(page);
  await expect(groupRow(page, LAB)).toHaveCount(0); // nothing for a month: hidden
  await expect(side(page).locator("#agents")).toContainText("1 hidden group");
  moved = true;
  await page.reload();
  await expect(groupRow(page, LAB)).toBeVisible(); // just changed: in view
});

test("Manage groups opens from the settings panel: a new group named at its head, a group renamed in its row", async ({
  page,
}) => {
  await home(page, {}, { [LAB]: "Lab work" });
  const asked = await groupsCalls(page, (c) =>
    c.call === "tree.make"
      ? { made: `group:${String(c.name)}`, ...listFrom({ titles: { [String(c.name)]: String(c.name) } }) }
      : {},
  );
  await open(page);
  await expect(side(page).locator("#agents .aside-head .manage-groups")).toHaveCount(0); // not in the list's head
  await manage(page); // from the settings panel
  await expect(page.locator("#about")).toBeHidden(); // closed as the panel opens

  const box = panel(page).locator(".mg-input");
  const made = panel(page).locator(".br-title button.mg-new");
  await expect(made).toHaveText("New group");
  await made.click();
  await expect(box).toBeFocused();
  await expect(box).toHaveAttribute("placeholder", "Group name");
  await box.press("Escape"); // the box closed, not the panel
  await expect(box).toHaveCount(0);
  await expect(panel(page)).toBeVisible();
  await made.click();
  await box.fill("Ideas");
  await box.press("Enter");
  await expect.poll(() => asked).toEqual([{ call: "tree.make", name: "Ideas", kind: "group" }]);
  await expect(box).toHaveCount(0);

  // renamed in its row: its title in the box; its own name again, its title dropped
  const rename = mgRow(page, "Lab work").getByRole("button", { name: "Rename Lab work" });
  await rename.click();
  await expect(box).toBeFocused();
  await expect(box).toHaveValue("Lab work");
  await box.fill("Papers");
  await box.press("Enter");
  await expect.poll(() => asked.slice(1)).toEqual([{ call: "tree.rename", node: `group:${LAB}`, name: "Papers" }]);
  await rename.click();
  await box.fill(LAB);
  await box.press("Enter");
  await expect.poll(() => asked.slice(2)).toEqual([{ call: "tree.rename", node: `group:${LAB}`, name: "" }]);
  // another group's title: refused, said why, nothing asked
  await rename.click();
  await box.fill(GATHERER.toUpperCase());
  await box.press("Enter");
  await expect(page.locator(".pane-note", { hasText: `A group called "${GATHERER}" is already there` })).toBeVisible();
  expect(asked).toHaveLength(3);
});
