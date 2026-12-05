// The Chat view (page.html: "the Files view", "the chat"): turns, the latest whole and the earlier folded; on top, the
// switches of what each turn shows and "Collapse all" / "Expand all"; a turn's files under its message on a click --
// in Chat's panel (apps/chat), the pane's frame.
import { chat, expect, test } from "./test";
import { CLAUDE, CODEX, masks, openActor } from "./home";
import { pointerOffList, popupPage } from "./sidebar";

test("shows a Claude Code actor's latest turn whole and its earlier turns folded", async ({ page }) => {
  await openActor(page, CLAUDE);
  const main = chat(page).locator("#main");
  await expect(main).toContainText("Ahoy, Bob!");
  await expect(main).toContainText("earlier turns");
  // the pointer off the actor clicked: its hover card, come as the pointer rested there, not drawn over the turns
  await pointerOffList(page);
  await expect(popupPage(page).locator("#actor-card")).toBeHidden();
  await expect(main).toHaveScreenshot("chat-claude.png", { mask: masks(page) });
});

test("shows a `!` command as a bash bubble, its output under it", async ({ page }) => {
  await openActor(page, CLAUDE);
  const bang = chat(page).locator("#main").getByText("echo", { exact: true }).first();
  await expect(bang).toBeVisible();
  await expect(chat(page).locator("#main")).toContainText("bang");
});

test("opens a folded turn and its files on a click, and folds the files alone again", async ({ page }) => {
  await openActor(page, CLAUDE);
  const main = chat(page).locator("#main");
  const turn = main.getByText("Reply with just: ok", { exact: true });
  await turn.click();
  await expect(main).toContainText("ok");
  const box = main.locator(".fl-turn:has(.fl-files) .fl-files");
  await expect(box).toBeVisible();
  await expect(main).toHaveScreenshot("chat-turn-open.png", { mask: masks(page) });
  await turn.click();
  await expect(box).toHaveCount(0);
  await expect(main).toContainText("ok"); // the turn still open
});

test("shows the agent's commands among its messages, and folds or shows every turn at once", async ({ page }) => {
  await openActor(page, CLAUDE);
  const main = chat(page).locator("#main");
  const tools = main.locator(".fl-tools");
  await expect(tools.locator(".fl-show")).toHaveText(["Messages", "Thoughts", "Commands"]);
  await tools.getByRole("button", { name: "Commands" }).click();
  await expect(tools.getByRole("button", { name: "Commands" })).toHaveAttribute("aria-pressed", "true");
  await expect(main.locator(".fl-step").first()).toBeVisible();
  await expect(main).toHaveScreenshot("chat-commands.png", { mask: masks(page) });
  await tools.getByRole("button", { name: "Expand all" }).click();
  await expect(main.locator(".fl-turn.folded")).toHaveCount(0);
  await tools.getByRole("button", { name: "Collapse all" }).click();
  await expect(main.locator(".fl-turn:not(.on):not(.folded)")).toHaveCount(0);
});

test("shows a Codex actor's chat", async ({ page }) => {
  await openActor(page, CODEX);
  await expect(chat(page).locator("#main")).toContainText("echo hi");
  // the pointer off the actor clicked, to empty space under the chat: its hover card not drawn over the turns
  await pointerOffList(page);
  await expect(popupPage(page).locator("#actor-card")).toBeHidden();
  await expect(chat(page).locator("#main")).toHaveScreenshot("chat-codex.png", { mask: masks(page) });
});
