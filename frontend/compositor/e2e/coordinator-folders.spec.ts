// COORDINATOR AGENTS OVER FOLDERS (coordinators.py; features/layout/panes.js's crewButton and openCoordinator, apps/sidebar/panel/src/list/list.ts's
// crewRow): none until the reader starts one, over any folder -- a folder in a group, a group, a folder of groups, or
// everything (the list's head) -- from its owl. One it has is listed at the top of its node, with no button hiding it
// and never a face on the node's line; folding the node folds it away with the rest (under a folded folder it stays
// only while open in a pane, as the folder's actors do). One above groups, in a group of one of its own as the server
// lists it, is at its node: the one over everything at the list's top, never as an actor on its own.
import { appsTreeAs, withViews, type ListViews } from "./list-tree";
import type { Page } from "@playwright/test";
import { expect, homeRouted, homeStill, Refusal, test } from "./test";
import { CLAUDE, CODEX, GATHERER, open } from "./home";
import { side, sidebarAs } from "./sidebar";

type Agent = { channel: string; harness?: string; [k: string]: unknown };
type Group = { name: string; agents: Agent[]; [k: string]: unknown };
const EDITOR = 7;
const OVER_ALL = "c0000000-0000-4000-8000-0000000000a1";
const crewOf = (a: Agent, over: string) =>
  Object.assign(a, { role: "coordinator", over, avatar: "animal/koala", last_user_message: null, name: null });

// The server's home, merged, with Claude Code in the folder Editor of demo -- and, as asked, the Codex actor the
// coordinator agent over Editor (or over demo itself), and one over everything in its group of one
async function withEditor(page: Page, crews: { folder?: boolean; group?: boolean; all?: boolean }) {
  let editor: Partial<ListViews> = {}; // (the faked tree, in the home and in the apps' lists read after it)
  await appsTreeAs(page, () => editor);
  await homeRouted(page, (home) => {
    const demo = home.gatherers.find((x: Group) => x.name === GATHERER) as Group;
    const claude = demo.agents.find((a) => a.harness === "claude")!;
    const codex = demo.agents.find((a) => a.harness === "codex")!;
    editor = {
      folders: {
        [GATHERER]: {
          folders: [{ id: EDITOR, parent: null, name: "Editor", closed: null }],
          filed: { [claude.channel]: EDITOR },
        },
      },
    };
    withViews(home, editor);
    if (crews.folder) crewOf(codex, `folder:${EDITOR}`);
    if (crews.group)
      Object.assign(codex, { role: "coordinator", avatar: "animal/koala", last_user_message: null, name: null });
    if (crews.all)
      home.gatherers.push({
        ...demo,
        name: `self:${OVER_ALL}`,
        alone: true,
        agents: [crewOf({ ...codex, channel: OVER_ALL, session: null }, "all")],
      });
    home.merged = true;
    home.harnesses = ["claude", "codex"]; // harnesses a coordinator agent can start on, as on a machine that has them
    for (const h of home.harnesses) home.harness_info[h] = { ...home.harness_info[h], runs: true };
    return home;
  });
  await homeStill(page);
}

const folderLine = (page: Page) => side(page).locator("#agents .folder-line", { hasText: "Editor" });
const crews = (page: Page) => side(page).locator("#agents .agent.coordinator");

test("a folder's coordinator agent is listed at the top of its folder, no face on its line, folding away with it", async ({
  page,
}) => {
  await withEditor(page, { folder: true });
  await open(page); // (the Codex actor, its coordinator agent, shown in the pane)
  await expect(folderLine(page).locator(".fbtn")).toHaveAttribute("aria-expanded", "false");
  await expect(folderLine(page).locator(".act.crew")).toHaveCount(0); // no face on the line, nor a start in its buttons
  const peek = side(page).locator("#agents .folder-line + .f-kids.peek .agent");
  await expect(peek).toHaveCount(1); // the folder folded: its coordinator agent in view only as it is in a pane
  await expect(peek).toHaveClass(/coordinator/);
  const groupStart = side(page).locator("#agents .gatherer-row .act.crew");
  await expect(groupStart).toHaveAttribute("aria-label", /^Start a coordinator agent/); // the group has none of its own
  await folderLine(page).locator(".fbtn").click();
  const kids = side(page).locator("#agents .folder-line + .f-kids");
  const first = kids.locator(".agent").first();
  await expect(first).toHaveClass(/coordinator/); // first in its folder
  const hexagon = /\/avatars\/animal\/koala\.svg\?frame=hexagon$/; // its own avatar, in a hexagon
  await expect(first.locator(".avatar img")).toHaveAttribute("src", hexagon);
  await expect(first.locator(".save-btn")).toHaveCount(0); // nothing hides it
  await expect(crews(page)).toHaveCount(1); // not at its group's top as well
  // another actor shown in the pane instead, then the folder folded: the coordinator agent folds away with the rest
  await kids.locator(".agent", { hasText: CLAUDE }).click();
  await folderLine(page).locator(".fbtn").click();
  await expect(folderLine(page).locator(".fbtn")).toHaveAttribute("aria-expanded", "false");
  await expect(peek).toHaveCount(1);
  await expect(peek).toContainText(CLAUDE); // the actor in the pane, in view
  await expect(crews(page)).toHaveCount(0);
});

test("a folder with none starts one over itself from its owl", async ({ page }) => {
  await withEditor(page, {});
  const asked: Record<string, unknown>[] = [];
  await sidebarAs(page, {
    answers: {
      "agents.coordinator": (body) => {
        asked.push(body);
        throw new Refusal("invalid", "not in this test");
      },
    },
  });
  await open(page);
  await expect(crews(page)).toHaveCount(0);
  await folderLine(page).hover();
  await folderLine(page).locator(".f-acts .act.crew").click();
  await expect.poll(() => asked.length).toBe(1);
  expect(asked[0].over).toBe(`folder:${EDITOR}`);
});

test("one over everything is listed at the list's top, not as an actor on its own", async ({ page }) => {
  await withEditor(page, { all: true });
  await open(page);
  await expect(side(page).locator("#agents .crew-top .agent.coordinator")).toBeVisible();
  await expect(side(page).locator("#agents .gatherer.alone")).toHaveCount(0);
  await expect(side(page).locator("#agents .aside-head .act.crew")).toHaveCount(0); // no owl in the head: it has one
  await expect(side(page).locator("#agents .agent", { hasText: CODEX })).toBeVisible(); // the group's own actors as ever
});

test("a group's coordinator agent is listed at its top, no face on its row, and folds away with the group", async ({
  page,
}) => {
  await withEditor(page, { group: true });
  await open(page);
  const groupRow = side(page).locator("#agents .gatherer-row");
  await expect(groupRow.locator(".act.crew")).toHaveCount(0); // it has one: no owl on the group's row
  const first = side(page).locator("#agents .g-kids").first().locator(".agent").first();
  await expect(first).toHaveClass(/coordinator/);
  await groupRow.locator(".name").click(); // the group folded
  await expect(groupRow.locator(".name")).toHaveAttribute("aria-expanded", "false");
  await expect(crews(page)).toHaveCount(0); // folded away, as the rest of the group
  await expect(side(page).locator("#agents .agent", { hasText: CLAUDE })).toHaveCount(0);
  await expect(groupRow.locator(".act.crew")).toHaveCount(0); // nor a face on its row in its place
});
