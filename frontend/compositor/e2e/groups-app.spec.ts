// Groups, Galaxia's first party app of the overlay slot (apps/groups): Manage groups is its panel, in a frame of its own
// over the screen below the top bar -- opened from the settings panel, closed by Esc (its frame's own, kept from the
// page while a box or a question in it takes it) and by its × -- and what a change made there takes, the page follows
// (layout.follow): the list reads its home again, shows open the folders it went into, and says what was done
// (notify.say).
import type { Page } from "@playwright/test";
import { atEnd, expect, test } from "./test";
import { CLAUDE, GATHERER, open, openSettled } from "./home";
import { channelOf, newFolder, noFolders, treeOf } from "./folder-tree";
import { groups, groupsCalls, groupsHome, manage, mgRow, panel, question } from "./manage";
import { side } from "./sidebar";

const LAB = "lab";
type Agent = { channel: string; harness?: string; [k: string]: unknown };

// The home on its one database, with a second group, lab, of one actor; once `moved.channel` names one, it is lab's
async function twoGroups(page: Page, moved: { channel: string | null }) {
  await groupsHome(page, (home) => {
    const demo = home.gatherers.find((x) => x.name === GATHERER)!;
    const codex = demo.agents.find((a: Agent) => a.harness === "codex")!;
    const lab: { name: string; agents: Agent[]; [k: string]: unknown } = {
      ...demo,
      name: LAB,
      agents: [{ ...codex, channel: "1ab00000-0000-4000-8000-0000000000a1", name: null, last_user_message: "Lab" }],
    };
    if (moved.channel) {
      lab.agents.push(...demo.agents.filter((a: Agent) => a.channel === moved.channel));
      demo.agents = demo.agents.filter((a: Agent) => a.channel !== moved.channel);
    }
    home.gatherers.push(lab);
    home.merged = true;
    return home;
  });
}
const inGroup = (page: Page, name: string, text: string) =>
  side(page)
    .locator("#agents .gatherer", { has: side(page).locator(".gatherer-row", { hasText: name }) })
    .locator(".agent", { hasText: text });

test("Manage groups is Groups' panel over the screen: opened from the settings panel, closed by Esc and its ×", async ({
  page,
}) => {
  await twoGroups(page, { channel: null });
  await open(page);
  const overlay = page.locator("#slot-overlay");
  const pane = overlay.locator(".app-pane[data-app=groups]");
  await expect(pane).toHaveCount(1); // (placed, out of sight)
  await expect(overlay).toBeHidden();
  // laid out while its button is in sight (the settings panel open), so it draws in the page's first frame once pressed
  await expect(pane).not.toHaveAttribute("data-warm");
  await page.locator("#about-btn").click();
  await expect(pane).toHaveAttribute("data-warm", "");
  await expect(overlay).toBeHidden();
  await page.locator("#about-btn").click();
  await expect(pane).not.toHaveAttribute("data-warm");
  await manage(page);
  await expect(page.locator("html")).toHaveAttribute("data-overlay", "groups");
  await expect(mgRow(page, LAB)).toBeVisible();
  // Esc in a box being named closes that box; then Esc closes the overlay (Groups' own, as ui.close)
  await mgRow(page, LAB).hover();
  await mgRow(page, LAB)
    .getByRole("button", { name: `New folder in ${LAB}` })
    .click();
  const box = panel(page).locator(".mg-input");
  await expect(box).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(box).toHaveCount(0);
  await expect(overlay).toBeVisible();
  await panel(page).locator("h3").click(); // (the keyboard in its frame)
  await page.keyboard.press("Escape");
  await expect(overlay).toBeHidden();
  await expect(page.locator("html")).not.toHaveAttribute("data-overlay", "groups");
  // opened again: there as it was, and closed by its own ×
  await manage(page);
  await expect(mgRow(page, CLAUDE)).toBeVisible();
  await panel(page).getByRole("button", { name: "Close", exact: true }).click();
  await expect(overlay).toBeHidden();
});

test("a move made in Manage groups is followed by the page: its list read again, what was done said", async ({
  page,
}) => {
  const moved = { channel: null as string | null };
  await twoGroups(page, moved);
  let claude = "";
  const calls = await groupsCalls(page, (c) => {
    if (c.call === "groups.move_plan")
      return { actors: c.channels, from: GATHERER, to: LAB, folder: null, before: {}, after: {} };
    moved.channel = claude;
    return { moved: { actors: c.channels, apps: [], joined: {}, from: GATHERER, to: LAB }, folders: {}, tasks: {} };
  });
  await open(page);
  claude = (await side(page).locator("#agents .agent", { hasText: CLAUDE }).getAttribute("data-key"))!.slice(
    GATHERER.length + 1,
  );
  await expect(inGroup(page, GATHERER, CLAUDE)).toBeVisible();
  await manage(page);
  await mgRow(page, CLAUDE).dragTo(mgRow(page, LAB));
  await expect(question(page).locator("h3")).toHaveText(`Move to the ${LAB} group?`);
  await question(page).getByRole("button", { name: "Move" }).click();
  await expect(question(page)).toHaveCount(0);
  expect(calls).toEqual([
    { call: "groups.move_plan", group: GATHERER, to: LAB, channels: [claude] },
    { call: "groups.move", group: GATHERER, to: LAB, channels: [claude] },
  ]);
  await expect(page.locator(".pane-note")).toHaveText(`Moved to the ${LAB} group`); // (notify.say)
  await expect(inGroup(page, LAB, CLAUDE)).toBeVisible(); // the list's home read again (layout.follow)
  await expect(inGroup(page, GATHERER, CLAUDE)).toHaveCount(0);
  await expect(mgRow(page, CLAUDE)).toBeVisible(); // and Manage groups' own, lab's now
  await expect(groups(page).locator(".mg-row.actor", { hasText: CLAUDE })).toHaveAttribute(
    "data-key",
    `${LAB}/${claude}`,
  );
});

test("a move made in Manage groups into a folder folded in the list shows it open there, what moved in it (layout.follow's open)", async ({
  page,
}) => {
  await groupsHome(page, (home) => ({ ...home, merged: true })); // (Manage groups: the home's one database)
  atEnd(noFolders);
  const [work, later] = [await newFolder(page, "Work"), await newFolder(page, "Later")];
  await page.request.post("/api/folders", {
    data: { gatherer: GATHERER, do: "file", channels: [await channelOf(page, "claude")], folder: work },
  });
  await open(page);
  const fold = side(page).locator("#agents .folder-line", { hasText: "Work" }).locator(".fbtn");
  await expect(fold).toHaveAttribute("aria-expanded", "false"); // folded (none opened it here): what is in it unseen
  await expect(side(page).locator("#agents .f-kids .agent", { hasText: CLAUDE })).toHaveCount(0);
  await manage(page);
  await mgRow(page, "Later").dragTo(mgRow(page, "Work")); // (in Groups' frame: its own drag and drop) at once
  await expect.poll(async () => (await treeOf(page)).folders.find((f) => f.id === later)?.parent).toBe(work);
  await expect(fold).toHaveAttribute("aria-expanded", "true"); // shown open in the list, to show where it went
  await expect(side(page).locator("#agents .f-kids .folder-line", { hasText: "Later" })).toBeVisible();
});

test("Manage groups, drawn out of sight, takes no keys as the home changes: the frame that has them keeps them", async ({
  page,
}) => {
  await openSettled(page); // (the keys given the Sidebar's frame once nothing loading out of sight takes them)
  const focused = () =>
    page.evaluate(() => (document.activeElement?.closest(".app-pane") as HTMLElement | null)?.dataset.app ?? null);
  // the keys in the Sidebar's frame (its list pressed)
  await side(page).locator("#agents .agent").first().click();
  await expect.poll(focused).toBe("sidebar");
  try {
    // a row of Manage groups made, then taken out, as the home changes -- the panel out of sight all along
    await newFolder(page, "Later");
    await expect(mgRow(page, "Later")).toHaveCount(1);
    await noFolders(page);
    await expect(mgRow(page, "Later")).toHaveCount(0);
    await page.waitForTimeout(200);
    expect(await focused()).toBe("sidebar");
  } finally {
    await noFolders(page);
  }
});
