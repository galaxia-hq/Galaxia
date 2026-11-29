// The Chat view (page.html: "the Files view", "the chat"): turns, the latest whole and the earlier folded, and
// beside them each turn's files and commands -- in Chat's panel (apps/chat), the pane's frame.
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

test("opens a folded turn on a click, and folds it again", async ({ page }) => {
  await openActor(page, CLAUDE);
  const main = chat(page).locator("#main");
  const turn = main.getByText("Reply with just: ok", { exact: true });
  await turn.click();
  await expect(main).toContainText("ok");
  await expect(main).toHaveScreenshot("chat-turn-open.png", { mask: masks(page) });
  await turn.click();
});

test("opens the files and commands beside the turn", async ({ page }) => {
  await openActor(page, CLAUDE);
  await chat(page).locator("#main button.fl-bar").click();
  await expect(chat(page).locator("#main .fl-side")).toBeVisible();
  await expect(chat(page).locator("#main")).toHaveScreenshot("chat-side.png", { mask: masks(page) });
});

test("shows a Codex actor's chat", async ({ page }) => {
  await openActor(page, CODEX);
  await expect(chat(page).locator("#main")).toContainText("echo hi");
  // the pointer off the actor clicked, to empty space under the chat: its hover card not drawn over the turns
  await pointerOffList(page);
  await expect(popupPage(page).locator("#actor-card")).toBeHidden();
  await expect(chat(page).locator("#main")).toHaveScreenshot("chat-codex.png", { mask: masks(page) });
});
