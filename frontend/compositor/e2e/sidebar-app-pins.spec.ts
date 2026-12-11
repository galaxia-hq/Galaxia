import { appPane } from "./app-home";
import { GATHERER, open } from "./home";
import { menuItem, startable } from "./sidebar-starts-kit";
import { side, sidebarAs, sideBox } from "./sidebar";
import { expect, homeStill, oneProcess, PASS, test } from "./test";

oneProcess();

test("an app pin focuses its existing instance, survives closing and reload, and opens a new instance", async ({
  page,
  request,
}) => {
  const current = await request.post("/api/apps/open", {
    data: { app: "notepad", gatherer: GATHERER, folder: "/w/pinned-notepad" },
  });
  expect(current.ok()).toBe(true);
  const { id } = (await current.json()) as { id: string };
  const routed = await sidebarAs(page, { answers: { "apps.open": () => PASS } });
  const opens = () => routed.calls.filter((call) => call.call === "apps.open");
  await open(page);

  const sidebar = side(page);
  const pinApps = sidebar.getByRole("button", { name: "Pin apps", exact: true });
  const pin = sidebar.getByRole("group", { name: "Pinned apps", exact: true }).getByRole("button", {
    name: "Open Notepad",
    exact: true,
  });
  const pane = appPane(page, "notepad");
  const shownInstance = async () => new URL((await pane.locator("iframe").getAttribute("src"))!).searchParams;
  await pinApps.click();
  await menuItem(page, "Pin Notepad").click();
  await expect(pin).toHaveAttribute("data-open", "true");

  await pin.click();
  await expect(pane).toBeVisible();
  expect((await shownInstance()).get("instance")).toBe(id);
  expect(opens()).toHaveLength(0);

  await pane.locator(".app-x").click();
  await expect(pane).toHaveCount(0);
  await expect(pin).toBeVisible();
  await expect(pin).not.toHaveAttribute("data-open", "true");
  await page.reload();
  await expect(pin).toBeVisible();

  await sidebar.locator("#agents .lb-fold").click();
  await expect(sidebar.locator("#rail .pinned-app")).toBeVisible();
  await homeStill(page); // The compositor must show the new instance before its home watcher hears about the group.
  await pin.click();
  await expect(pane).toBeVisible();
  const created = await shownInstance();
  expect(created.get("instance")).toBeTruthy();
  expect(created.get("instance")).not.toBe(id);
  expect(opens()).toHaveLength(1);
  await expect(pin).toHaveAttribute("data-open", "true");

  await sidebar.locator("#list-btns .lb-fold").click();
  await pinApps.click();
  await menuItem(page, "Unpin Notepad").click();
  await expect(pin).toHaveCount(0);
  await expect(pane).toBeVisible();
  await pane.locator(".app-x").click();
  await expect(pane).toHaveCount(0);
});

test("a pinned app that starts with an agent opens its usual setup", async ({ page }) => {
  const routed = await sidebarAs(page, {
    home: startable("/work/demo", ["claude"], (home) => {
      home.merged = true;
    }),
    answers: { "apps.open": () => PASS, "apps.start": () => PASS },
  });
  await open(page);
  const sidebar = side(page);
  await sidebar.getByRole("button", { name: "Pin apps", exact: true }).click();
  await menuItem(page, "Pin Scribe").click();
  await sidebar.getByRole("button", { name: "Open Scribe", exact: true }).click();
  await expect(sideBox(page).locator(".head")).toContainText("New Scribe");
  expect(routed.calls.filter((call) => call.call === "apps.open" || call.call === "apps.start")).toEqual([]);
});
