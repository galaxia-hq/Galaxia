import { readFile } from "node:fs/promises";
import { chat, chatAs, expect, test } from "./test";
import { CODEX, openActor } from "./home";
import { openSettings, settings, settingsPane } from "./settings-app";

test.afterEach(async ({ request }) => {
  const reset = await request.post("/api/apps/settings", {
    data: {
      app: "chat",
      settings: { chat_style: "Chat view", terminal_background_light: "", terminal_background_dark: "" },
    },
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
  await choice.selectOption("Terminal view");
  await expect(choice).toHaveValue("Terminal view");
  await app.getByLabel("Dark background", { exact: true }).fill("#000000");
  await app.getByRole("button", { name: "Apply dark background" }).click();
  await expect(app.getByRole("button", { name: "Reset dark background" })).toBeVisible();
  await choice.selectOption("Chat view");
  await expect(card).toHaveAttribute("data-chat-layout", "bubbles");
  await expect(app.getByLabel("Dark background", { exact: true })).toHaveCount(0);
  await choice.selectOption("Terminal view");
  await expect(app.getByLabel("Dark background", { exact: true })).toHaveValue("#000000");
  await settingsPane(page).locator(".app-x").click();
  await expect(card).toHaveAttribute("data-chat-layout", "transcript");
  await expect(card).toHaveAttribute("data-chat-prompt", "›");
  await expect(card.locator(".fl-talk")).toHaveCSS("font-size", "13px");
  await expect(card.locator(".fl-talk")).toHaveCSS("line-height", "normal");
  await expect(card.locator(".chat-style-footer")).toBeVisible();
  await expect(card).toHaveCSS("--chat-dark-surface", "#000000");
  await expect(card).toHaveCSS("--chat-dark-text", "#ffffff");
  await expect(card).not.toContainText("Shift+Enter for newline");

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

test("animates Working in Terminal view and honors reduced motion", async ({ page, request }) => {
  const saved = await request.post("/api/apps/settings", {
    data: { app: "chat", settings: { chat_style: "Terminal view" } },
  });
  expect(saved.ok()).toBe(true);
  await chatAs(page, (v) => ({ ...v, current: { ...(v.current as object), state: "working" } }));
  await openActor(page, CODEX);
  const now = chat(page).locator(".fl-working:not(.fl-finished) .now");
  await expect(now).toBeVisible();
  const animation = () => now.evaluate((el) => getComputedStyle(el, "::before").animationName);
  await expect.poll(animation).toBe("chat-working-spin");
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect.poll(animation).toBe("none");
});
