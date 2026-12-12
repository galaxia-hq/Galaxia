import { appPane } from "./app-home";
import { GATHERER, open } from "./home";
import { listCalls, PASS, Refused } from "./list-calls";
import { popupPage, side } from "./sidebar";
import { expect, test } from "./test";

for (const result of ["success", "refusal", "already closed"] as const) {
  test(`Close hides a panel before the server answers and reconciles ${result}`, async ({ page, request }) => {
    let release = () => {};
    const answer = new Promise<void>((resolve) => (release = resolve));
    const calls = await listCalls(
      page,
      async () => {
        await answer;
        if (result !== "success") throw new Refused("refused", "Test close refused");
        return PASS;
      },
      /^apps\.close$/,
    );
    await open(page);
    const opened = await request.post("/api/apps/open", { data: { app: "notepad", gatherer: GATHERER } });
    expect(opened.ok(), await opened.text()).toBe(true);
    const { id } = (await opened.json()) as { id: string };
    const dock = side(page).getByRole("button", { name: "Open Notepad", exact: true });
    await dock.click();
    const pane = appPane(page, "notepad");
    const field = pane.frameLocator("iframe").locator("#text");
    await field.fill("Kept in the open panel");
    const bounds = await pane.boundingBox();
    try {
      if (result === "refusal") {
        await dock.click({ button: "right" });
        await popupPage(page).getByRole("menuitem", { name: "Close Notepad", exact: true }).click();
      } else await pane.getByRole("button", { name: "Close Notepad", exact: true }).click();
      await expect.poll(() => calls).toEqual([{ call: "apps.close", group: GATHERER, id }]);
      await expect(pane).toBeHidden();
      await expect(pane).toHaveCount(1);
      await expect(page.locator(".work > .lay-empty")).toBeVisible();
      if (result === "already closed")
        expect((await request.post("/api/apps/close", { data: { gatherer: GATHERER, instance: id } })).ok()).toBe(true);
    } finally {
      release();
    }

    if (result === "refusal") {
      await expect(pane).toBeVisible();
      await expect(field).toHaveValue("Kept in the open panel");
      expect(await pane.boundingBox()).toEqual(bounds);
      await expect(page.getByRole("status").filter({ hasText: "Test close refused" })).toBeVisible();
      await request.post("/api/apps/close", { data: { gatherer: GATHERER, instance: id } });
    }
    await expect(pane).toHaveCount(0);
    await expect(dock).not.toHaveAttribute("data-open", "true");
    if (result === "already closed")
      await expect(page.getByRole("status").filter({ hasText: "Test close refused" })).toHaveCount(0);
  });
}
