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

test("opens a turn's files at the left by its files button, shown on hover, and closes them alone", async ({
  page,
}) => {
  await openActor(page, CLAUDE);
  const main = chat(page).locator("#main");
  const head = main.locator(".fl-head", { hasText: "Reply with just: ok" });
  await expect(main.locator(".fl-side")).toHaveCount(0); // no panel, nor bar, until asked
  await head.hover();
  const button = head.locator(".fl-files-btn");
  await expect(button).toBeVisible();
  await button.click();
  await expect(main).toContainText("ok"); // the folded turn opened with them
  const side = main.locator(".fl-grid > .fl-side");
  await expect(side).toBeVisible();
  await expect(main).toHaveScreenshot("chat-turn-open.png", { mask: masks(page) });
  await head.hover();
  await button.click();
  await expect(side).toHaveCount(0);
  await expect(main).toContainText("ok"); // the turn still open
});

test("shows the agent's commands among its messages, and folds or shows every turn at once", async ({ page }) => {
  await openActor(page, CLAUDE);
  const main = chat(page).locator("#main");
  const tools = main.locator(".fl-tools");
  await expect(tools.locator(".fl-show")).toHaveText(["Messages", "Thoughts", "Commands", "Other agents", "Notices"]);
  const commands = tools.getByRole("checkbox", { name: "Commands" });
  await commands.check();
  await expect(commands).toBeChecked();
  await expect(main.locator(".fl-step").first()).toBeVisible();
  await expect(main).toHaveScreenshot("chat-commands.png", { mask: masks(page) });
  // its kinds: Skills left out, the skills loaded gone
  await tools.getByRole("button", { name: "Which kinds of command" }).click();
  await expect(tools.locator(".fl-kinds-pop")).toBeVisible();
  await expect(main).toHaveScreenshot("chat-command-kinds.png", { mask: masks(page) });
  await tools.getByRole("checkbox", { name: "Skills" }).uncheck();
  await expect(main.locator(".fl-step")).toHaveCount(0);
  await page.keyboard.press("Escape");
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
