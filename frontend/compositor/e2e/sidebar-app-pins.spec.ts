import { appPane } from "./app-home";
import { GATHERER, open } from "./home";
import { menuItem, startable } from "./sidebar-starts-kit";
import { side, sidebarAs, sideBox } from "./sidebar";
import { expect, homeStill, oneProcess, PASS, test } from "./test";

oneProcess();

test("an open app joins the dock, stays after closing and reload, and launches from the folded rail", async ({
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
  const pin = sidebar.getByRole("group", { name: "App Dock", exact: true }).getByRole("button", {
    name: "Open Notepad",
    exact: true,
  });
  const pane = appPane(page, "notepad");
  const shownInstance = async () => new URL((await pane.locator("iframe").getAttribute("src"))!).searchParams;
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
  await expect(sidebar.locator("#rail .dock-app")).toBeVisible();
  await homeStill(page); // The compositor must show the new instance before its home watcher hears about the group.
  await pin.click();
  await expect(pane).toBeVisible();
  const created = await shownInstance();
  expect(created.get("instance")).toBeTruthy();
  expect(created.get("instance")).not.toBe(id);
  expect(opens()).toHaveLength(1);
  await expect(pin).toHaveAttribute("data-open", "true");

  await sidebar.locator("#list-btns .lb-fold").click();
  await pin.click({ button: "right" });
  await menuItem(page, "Remove from Dock").click();
  await expect(pin).toBeVisible();
  await expect(pane).toBeVisible();
  await pane.locator(".app-x").click();
  await expect(pane).toHaveCount(0);
  await expect(pin).toHaveCount(0);
});

test("one dock icon lists and opens either app instance", async ({ page, request }) => {
  const opened = await Promise.all(
    ["first", "second"].map(async (name) => {
      const response = await request.post("/api/apps/open", {
        data: { app: "notepad", gatherer: GATHERER, folder: "/w/" + name },
      });
      expect(response.ok()).toBe(true);
      const { id } = (await response.json()) as { id: string };
      const renamed = await request.post("/api/apps/rename", { data: { gatherer: GATHERER, instance: id, name } });
      expect(renamed.ok()).toBe(true);
      return id;
    }),
  );
  await open(page);
  const notepad = side(page).getByRole("button", { name: "Open Notepad", exact: true });
  await expect(notepad).toHaveCount(1);
  const pane = appPane(page, "notepad");
  await notepad.click({ button: "right" });
  await expect(menuItem(page, "first")).toBeVisible();
  await menuItem(page, "second").click();
  await expect(pane.locator("iframe")).toHaveAttribute("src", new RegExp("instance=" + opened[1]));
  await notepad.click({ button: "right" });
  await menuItem(page, "first").click();
  await expect(pane.filter({ visible: true }).locator("iframe")).toHaveAttribute(
    "src",
    new RegExp("instance=" + opened[0]),
  );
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
