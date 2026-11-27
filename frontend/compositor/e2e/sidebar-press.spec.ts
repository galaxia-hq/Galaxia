// A row of the Sidebar's pressed (step 11: the list the Sidebar's where the page asks, `?sidebar`): marked at once, as
// the page will show it -- before the page has said what it shows -- a task's as an actor's.
import { GATHERER } from "./home";
import { openSidebar, side, sideRows, sidebarHeld } from "./sidebar";
import { expect, test } from "./test";

test("a task's row is marked as it is pressed, before the page says what it shows; an app's row pressed, it is not", async ({
  page,
}) => {
  const home = await (await page.request.get("/api/home")).json();
  const agents: { harness: string; channel: string }[] = home.gatherers.find(
    (x: { name: string }) => x.name === GATHERER,
  ).agents;
  const [a, b] = agents.filter((x) => x.harness === "claude" || x.harness === "codex").map((x) => x.channel);
  await page.request.post("/api/tasks", {
    data: { gatherer: GATHERER, do: "add", to: a, items: [b], name: "Parser work" },
  });
  await page.request.post("/api/apps/open", { data: { app: "notepad", gatherer: GATHERER } }); // (in no task)
  const calls = await sidebarHeld(page, ["layout.show"]);
  await openSidebar(page);
  const task = side(page).locator("#agents .agent.task"),
    app = sideRows(page).filter({ hasText: "Notepad" });
  await app.locator(".a-main").click(); // shown: the task no longer the one selected
  await expect(task).not.toHaveAttribute("data-current", "true");
  await calls.hold(true); // (the page told nothing from now: its word never comes)
  await task.locator(".a-main").click();
  await expect(task).toHaveAttribute("data-current", "true");
  await expect
    .poll(async () => (await calls.made("layout.show")).map((a) => a.item))
    .toEqual([expect.stringMatching(/^app:/), expect.stringMatching(/^t\d+$/)]);
});
