// WHAT "+" DOES WITH AN APP (apps/sidebar/panel/src/list/tasks.ts's onTask; application_layer/server/app_policy.py): as its manifest says, or as the
// user chose it on the Apps page -- "join", put in the task (tasks.spec.ts); "folder", opened at the actor's directory
// and shown above the task, in no task, no agent attached (the Files app's); "no", not offered at all.
import type { Page } from "@playwright/test";
import { expect, test } from "./test";
import { GATHERER, open } from "./home";
import { appsFoundAs, listCalls, PASS } from "./list-calls";
import { taskHome, taskRow } from "./task-home";
import { popupPage, side } from "./sidebar";

// the apps as the server lists them, Notepad (the test app) said to do `onTask` when added to an actor or a task
async function notepadDoes(page: Page, onTask: string) {
  await appsFoundAs(page, (got) => {
    for (const a of got.apps) if (a.name === "notepad") a.on_task = onTask;
    return got;
  });
}

test('an app that opens at the agent\'s directory: "+" opens it there, above the task, in no task', async ({
  page,
}) => {
  await taskHome(page, true);
  await notepadDoes(page, "folder");
  // the list's calls (the Sidebar's): an app opened, anything put in a task -- not the home's own the page opens itself
  // (the slots': group "")
  const asked: Record<string, unknown>[] = [];
  await listCalls(
    page,
    (c) => {
      if (c.call !== "apps.open" || c.group !== "") asked.push(c);
      return PASS;
    },
    /^tree\.|^apps\.open$/,
  );
  await open(page);
  const row = taskRow(page);
  await row.hover();
  await row.locator(".task-add").click();
  const item = popupPage(page).locator(".row-menu[role=menu] [role=menuitem]", { hasText: "Notepad" });
  await expect(item).toContainText("opened at its directory, beside the task");
  await item.click();
  await expect(page.locator("#top-row > .app-pane[data-app=notepad]")).toHaveCount(1); // shown above the task
  expect(asked).toEqual([{ call: "apps.open", app: "notepad", group: GATHERER, folder: "/work/demo", reuse: true }]); // at the actor's directory, the one there if open; no agent attached, nothing put in the task
  await expect(row.locator(".t-faces .t-app")).toHaveCount(0); // not among the task's
});

test('an app not offered: "+" lists the agents, not it', async ({ page }) => {
  await taskHome(page, false);
  await notepadDoes(page, "no");
  await open(page);
  const row = side(page).locator("#agents .agent").first();
  await row.hover();
  await row.locator(".task-add").click();
  const menu = popupPage(page).locator(".row-menu[role=menu]");
  await expect(menu.locator("[role=menuitem] .nm").first()).toHaveText("Agent"); // (on the default harness)
  await expect(menu.locator("[role=menuitem]", { hasText: "Notepad" })).toHaveCount(0);
});
