// Sandboxes (apps/sandboxes; DESIGN.md, "Step 23", 23.6): the machines agents' commands run on, in the overlay slot --
// opened from the command palette, listing this Mac; opened by a task's menu in the list on that task ("Run commands on
// a machine…": its command answers the link to the task's place in the panel, which the list opens, the overlay shown
// on it); its form of a new machine, each kind its fields, the backend's refusal said; and a task's commands sent to
// this Mac's folder (an executor window there, in the task), then back; and what a job asks, answered (a folder there
// already where a folder is to be copied: the backend's state stood in for). No machine is added: that is its unit
// tests' (Docker faked) and the live check's.
import type { FrameLocator, Page } from "@playwright/test";
import { GATHERER, open } from "./home";
import { atEnd, expect, test } from "./test";
import { popupPage, side } from "./sidebar";

const paletteKey = process.platform === "darwin" ? "Meta+Shift+Space" : "Control+Shift+Space";
const overlay = (page: Page) => page.locator("#slot-overlay");
const panel = (page: Page): FrameLocator =>
  overlay(page).locator(".app-pane[data-app=sandboxes]").frameLocator("iframe");

/** The group's two actors made one task, named; undone at the test's end -> their channels. */
async function aTask(page: Page, name: string): Promise<string[]> {
  const home = await (await page.request.get("/api/home")).json();
  const agents: { channel: string; harness?: string }[] = home.gatherers.find(
    (x: { name: string }) => x.name === GATHERER,
  )!.agents;
  const [a, b] = agents.filter((x) => x.harness === "claude" || x.harness === "codex").map((x) => x.channel);
  const made = await page.request.post("/api/tasks", {
    data: { gatherer: GATHERER, do: "add", to: a, items: [b], name },
  });
  expect(made.ok(), await made.text()).toBe(true);
  atEnd((p) => p.request.post("/api/tasks", { data: { gatherer: GATHERER, do: "out", items: [a, b] } }));
  return [a, b];
}

/** Sandboxes opened from the command palette ("Open Sandboxes": the overlay's apps', the page's own). */
async function fromPalette(page: Page): Promise<void> {
  await expect(overlay(page).locator(".app-pane[data-app=sandboxes]")).toHaveCount(1); // (placed: the palette has it)
  await side(page)
    .locator("#agents")
    .click({ position: { x: 4, y: 4 } }); // (the keys the page's)
  await page.keyboard.press(paletteKey);
  const palette = page.getByRole("dialog", { name: "Commands" });
  await expect(palette).toBeVisible();
  await palette.getByRole("combobox").fill("sandboxes");
  await palette.getByRole("option", { name: /Open Sandboxes/ }).click();
  await expect(overlay(page)).toBeVisible();
}

test("opened from the palette: the machines, this Mac first; Esc closes it", async ({ page }) => {
  await open(page);
  await fromPalette(page);
  const local = panel(page).locator(".sbx-machine[data-machine=local]");
  await expect(local.locator(".sbx-name")).toHaveText("This Mac");
  await expect(local.locator(".sbx-state")).toHaveText("ready");
  await expect(local.getByRole("button", { name: "Remove" })).toHaveCount(0); // (not one it added)
  await panel(page).locator("h1").click(); // (the keyboard in its frame)
  await page.keyboard.press("Escape");
  await expect(overlay(page)).toBeHidden();
});

test("a task's menu opens it on that task; a task's commands sent to a folder of this Mac, then back", async ({
  page,
}) => {
  await open(page);
  await aTask(page, "Sandboxed work");
  const task = side(page).locator("#agents .agent.task").filter({ hasText: "Sandboxed work" });
  await task.hover();
  await task.locator(".row-more").click();
  await popupPage(page)
    .getByRole("menu", { name: /Apps' commands for Sandboxed work/ })
    .getByRole("menuitem", { name: /Run commands on a machine/ })
    .click();
  await expect(overlay(page)).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("data-overlay", "sandboxes");
  const pick = panel(page).getByRole("region", { name: "Where a task's commands run" });
  const taskBox = pick.getByRole("combobox", { name: "Task" });
  await expect(taskBox.locator("option:checked")).toHaveText(/Sandboxed work/);
  await expect(pick.locator(".sbx-note")).toContainText("Its commands run on this Mac now.");
  // this Mac, at a folder of its own: an executor window there, put in the task
  await pick.getByRole("combobox", { name: "Machine" }).selectOption("local");
  const folder = pick.getByRole("textbox", { name: "Folder there" });
  const home = (await (await page.request.get("/api/home")).json()) as { home_dir: string };
  await expect(folder).toHaveValue(home.home_dir); // (its default: the home folder)
  await expect(pick.locator(".sbx-note")).toContainText(
    `Every agent in it will run its commands and edits on this Mac, in ${home.home_dir}.`,
  );
  await pick.getByRole("button", { name: "Run here" }).click();
  const job = panel(page).locator(".sbx-job[data-job=run]").first();
  await expect(job).toHaveClass(/done/);
  await expect(job.locator("ol > li")).toHaveText([/Opening an executor at /, /Putting it in the task/]);
  await expect(pick.locator(".sbx-note")).toContainText(`Its commands run on this Mac, in ${home.home_dir} now.`);
  const apps = await (await page.request.get(`/api/apps?gatherer=${GATHERER}`)).json();
  const exe = (apps.instances as { id: string; app: string; folder: string }[]).find((i) => i.app === "executor")!;
  expect(exe.folder).toBe(home.home_dir);
  // back to this Mac's own tools: its executor window closed
  await pick.getByRole("button", { name: "Back to this Mac" }).click();
  await expect(pick.locator(".sbx-note")).toContainText("Its commands run on this Mac now.");
  const after = await (await page.request.get(`/api/apps?gatherer=${GATHERER}`)).json();
  expect((after.instances as { app: string }[]).filter((i) => i.app === "executor")).toEqual([]);
});

test("its form of a new machine: each kind its fields, what it needs said, the backend's refusal shown", async ({
  page,
}) => {
  await open(page);
  await fromPalette(page);
  await panel(page).getByRole("button", { name: "Add a machine" }).click();
  const form = panel(page).getByRole("form", { name: "Add a machine" });
  const kinds = form.getByRole("radiogroup", { name: "Kind" });
  await expect(kinds.locator("b")).toHaveText(["Your server", "A gcloud VM", "A container", "Any command"]);
  const add = form.getByRole("button", { name: "Add", exact: true });
  await expect(add).toBeDisabled();
  await expect(form.locator(".sbx-need")).toHaveText("Needs: Name, Server");
  await kinds.getByText("A gcloud VM").click();
  await expect(form.locator(".sbx-fields label > span")).toContainText(["Name", "Zone", "VM", "Project"]);
  await kinds.getByText("A container").click();
  await expect(form.getByRole("combobox", { name: "Runs on" }).locator("option")).toHaveText(["This Mac"]);
  await kinds.getByText("Your server").click();
  await form.getByRole("textbox", { name: "Name" }).fill("local"); // (this Mac's own name: refused)
  await form.getByRole("textbox", { name: "Server" }).fill("example.com");
  await expect(add).toBeEnabled();
  await add.click();
  await expect(panel(page).locator(".sbx-error")).toContainText("the name: letters, digits");
  await form.getByRole("button", { name: "Cancel" }).click();
  await expect(form).toHaveCount(0);
});

test("a job's question answered: a folder there already, the copy sent to another", async ({ page }) => {
  const answered: unknown[] = [];
  const job = {
    id: "j1",
    what: "add",
    machine: "vm",
    title: "Adding vm",
    state: "running",
    error: "",
    steps: [{ text: "Asking where to copy it: /home/u/work is there already", state: "doing", said: "" }],
    started: 1,
    ended: null,
    result: {},
    asking: { id: "q1", kind: "folder_there", folder: "/home/u/work", machine: "vm", from: "/Users/me/work" },
  };
  // (its backend's state, with a job that asks, until it is answered; the answer kept)
  await page.context().route(/\/api\/state(\?|$)/, async (route) => {
    const real = (await (await route.fetch()).json()) as Record<string, unknown>;
    await route.fulfill({ json: { ...real, jobs: answered.length ? [] : [job] } });
  });
  await page.context().route(/\/api\/answer(\?|$)/, async (route) => {
    answered.push(route.request().postDataJSON());
    await route.fulfill({ json: { ...job, asking: null } });
  });
  await open(page);
  await fromPalette(page);
  const asked = panel(page).getByRole("group", { name: "Where to copy it" });
  await expect(asked).toHaveText(/\/home\/u\/work is there already on vm\. Copy \/Users\/me\/work into it\?/);
  await expect(asked.getByRole("button")).toHaveText(["Copy into it", "Pick another folder", "Don't copy"]);
  await asked.getByRole("button", { name: "Pick another folder" }).click();
  const there = asked.getByRole("button", { name: "Copy there" });
  await expect(there).toBeDisabled();
  await asked.getByRole("textbox", { name: "Folder there" }).fill("work-2"); // (not a full path: not yet)
  await expect(there).toBeDisabled();
  await asked.getByRole("textbox", { name: "Folder there" }).fill("/home/u/work-2");
  await there.click();
  await expect.poll(() => answered).toEqual([{ job: "j1", choice: "other", folder: "/home/u/work-2" }]);
  await expect(asked).toHaveCount(0);
});
