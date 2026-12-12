import { readFile } from "node:fs/promises";
import { chat, expect, test } from "./test";
import { CODEX, openActor } from "./home";
import { openSettings, settings, settingsPane } from "./settings-app";

test.afterEach(async ({ request }) => {
  const reset = await request.post("/api/apps/settings", {
    data: { app: "chat", settings: { chat_style: "Galaxia" } },
  });
  expect(reset.ok()).toBe(true);
});

test("applies a terminal preset and an imported style to an open Chat", async ({ page }) => {
  await openActor(page, CODEX);
  const card = chat(page).locator("#main section.chat");
  await expect(card).toHaveAttribute("data-chat-layout", "bubbles");
  await openSettings(page, "manage-apps");
  const app = settings(page);
  await app.locator('.ap-row[data-app="chat"]').click();
  const choice = app.getByLabel("Chat style");
  await choice.selectOption("Codex-inspired");
  await expect(choice).toHaveValue("Codex-inspired");
  await settingsPane(page).locator(".app-x").click();
  await expect(card).toHaveAttribute("data-chat-layout", "transcript");
  await expect(card).toHaveAttribute("data-chat-prompt", "›");
  await expect(card.locator(".chat-style-footer")).toBeVisible();

  await openSettings(page, "manage-apps");
  const row = app.locator('.ap-row[data-app="chat"]');
  if (!(await choice.isVisible())) await row.click();
  const input = app.locator(".ap-chat-style input[type=file]");
  const upload = (buffer: Buffer) => input.setInputFiles({ name: "theme.json", mimeType: "application/json", buffer });
  await upload(Buffer.from('{"version":3}'));
  await expect(app.getByRole("alert")).toContainText("Style version");
  await upload(
    Buffer.from(
      JSON.stringify({
        version: 1,
        name: "My transcript",
        layout: "transcript",
        prompt: ">>",
        dark: { accent: "#fac047" },
      }),
    ),
  );
  await expect(app.locator(".ap-style-preview")).toBeVisible();
  const downloading = page.waitForEvent("download");
  await app.getByRole("button", { name: "Export JSON" }).click();
  const download = await downloading;
  expect(download.suggestedFilename()).toBe("chat-style.json");
  const exported = await readFile(await download.path());
  expect(JSON.parse(exported.toString("utf8"))).toEqual({
    version: 1,
    name: "My transcript",
    layout: "transcript",
    prompt: ">>",
    dark: { accent: "#fac047" },
  });
  await app.getByRole("button", { name: "Cancel" }).click();
  await upload(exported);
  await expect(app.locator(".ap-style-preview")).toBeVisible();
  await app.getByRole("button", { name: "Apply style" }).click();
  await expect(choice).toHaveValue("Custom");
  await settingsPane(page).locator(".app-x").click();
  await expect(card).toHaveAttribute("data-chat-prompt", ">>");
  await expect(card).toHaveCSS("--chat-dark-accent", "#fac047");
});
