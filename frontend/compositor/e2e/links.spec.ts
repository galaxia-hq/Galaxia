// Links clicked in an actor's pane (features/layout/pane-links.ts, openLink): opened in the app that takes the open-url
// intent, in the actor's task -- a new one put in the task of an actor that has none, else told the one it has. A page
// an app's panel asks for (the same intent): in one of no task, beside it. The app is Scribe, a test app
// (tests/apps/scribe/), whose panel says what it is handed and asks its backend to open it; the host's answers and its
// backend's are the routes here.
import type { Page } from "@playwright/test";
import { appOrigin, chat, closePanel, expect, fakePanelSocket, streamsAsRequests, test } from "./test";
import { CLAUDE, GATHERER, openActor } from "./home";
import { raise } from "./app-home";
import { listAppsAs } from "./list-calls";

const KEY = "0123456789abcdef";
const LINK = "https://example.com/docs";
const beside = process.platform === "darwin" ? "Meta" : "Control";
const appPane = (page: Page) => page.locator("#top-row > .app-pane[data-app=scribe]");
/** Whether `url` is Scribe KEY's panel asking its backend (galaxia.request: /api/<what>, the instance in its query) for
 * `what` -- "": for anything. */
const scribeAsked = (url: URL, what: string) =>
  url.origin === appOrigin("scribe") &&
  (what ? url.pathname === `/api/${what}` : url.pathname.startsWith("/api/")) &&
  url.searchParams.get("instance") === KEY;

/** The host as the test sets it: the Claude Code actor attached to Scribe KEY (the two one task) once `attached`
 * says so; POST /api/apps/open answered with that Scribe and recorded; its backend answering {}, the links it is asked
 * to open recorded. */
async function host(page: Page, attached: () => boolean) {
  const seen = { channel: "", opened: [] as Record<string, unknown>[], links: [] as string[] };
  const task = () => ({ tasks: [{ id: 99, name: "" }], tasked: { [seen.channel]: 99, [`app:${KEY}`]: 99 } });
  await page.route("**/api/home", async (route) => {
    const home = await (await route.fetch()).json();
    seen.channel = home.gatherers
      .find((g: { name: string }) => g.name === GATHERER)
      .agents.find((a: { harness: string }) => a.harness === "claude").channel;
    if (attached()) home.tasks = { ...(home.tasks || {}), [GATHERER]: task() };
    await route.fulfill({ json: home });
  });
  // a group's apps open, as the apps' host reads them (/api/apps?gatherer=) and the list does (apps.list of the group)
  const listed = (got: { instances: unknown[]; attached: Record<string, unknown>; tasks?: unknown }) => {
    if (attached()) {
      got.instances.push({ id: KEY, app: "scribe", gatherer: GATHERER, folder: "/work", title: "work", data: {} });
      got.attached[KEY] = [seen.channel];
      got.tasks = task();
    }
    return got;
  };
  await page.route("**/api/apps?gatherer=*", async (route) => {
    await route.fulfill({ json: listed(await (await route.fetch()).json()) });
  });
  await listAppsAs(page, (got) => listed(got as Parameters<typeof listed>[0]));
  await page.route("**/api/apps/open", async (route) => {
    if (route.request().postDataJSON().gatherer === "") return route.continue(); // (the home's own: the slots')
    seen.opened.push(route.request().postDataJSON());
    await route.fulfill({
      json: { id: KEY, app: "scribe", gatherer: GATHERER, folder: "/work", title: "work", data: {} },
    });
  });
  await streamsAsRequests(page);
  await page.route("**/api/stream*", (route) => route.abort());
  await page.route(
    (url) => scribeAsked(url, ""),
    (route) => route.fulfill({ json: {} }),
  );
  await fakePanelSocket(page, KEY);
  await page.route(
    (url) => scribeAsked(url, "open"),
    (route) => {
      seen.links.push(route.request().postDataJSON().url);
      return route.fulfill({ json: { done: LINK } });
    },
  );
  await page
    .context()
    .route("https://example.com/**", (route) => route.fulfill({ contentType: "text/html", body: "" }));
  return seen;
}

/** A link in the actor's pane, where a message's is -- as messages draw them (@galaxia/ui's md.ts): a tab of its own. */
async function addLink(page: Page) {
  await chat(page) // (Chat's panel: its frame, which hands its links to the page)
    .locator("#pane-here")
    .evaluate((pane, href) => {
      const a = Object.assign(document.createElement("a"), {
        id: "a-link",
        href,
        target: "_blank",
        rel: "noopener noreferrer",
      });
      a.textContent = "the docs";
      Object.assign(a.style, { position: "absolute", left: "40px", top: "60px", zIndex: "50" });
      pane.append(a);
    }, LINK);
  return chat(page).locator("#a-link");
}

test("a link of an actor with no app for it opens a new one in its task, at the link", async ({ page }) => {
  let opened = false;
  const seen = await host(page, () => opened);
  await page.route("**/api/apps/open", async (route) => {
    if (route.request().postDataJSON().gatherer === "") return route.continue(); // (the home's own: the slots')
    seen.opened.push(route.request().postDataJSON());
    opened = true; // the server puts the two in one task, the actor attached
    await route.fulfill({
      json: { id: KEY, app: "scribe", gatherer: GATHERER, folder: "/work", title: "work", data: {} },
    });
  });
  await openActor(page, CLAUDE);
  await (await addLink(page)).click();
  await expect(appPane(page)).toHaveCount(1);
  await expect.poll(() => seen.links).toEqual([LINK]); // told its panel, which asked its backend to open it
  expect(seen.opened).toEqual([expect.objectContaining({ app: "scribe", gatherer: GATHERER, channel: seen.channel })]);
  await expect(page).toHaveURL(/127\.0\.0\.1/); // still the dashboard, no tab of its own
});

test("a link of an actor with one opens in it, no other made", async ({ page }) => {
  const seen = await host(page, () => true);
  await openActor(page, CLAUDE);
  await page.mouse.move(0, 0);
  const link = await addLink(page);
  await link.click();
  await expect(appPane(page)).toHaveCount(1);
  await expect.poll(() => seen.links).toEqual([LINK]);
  await link.click(); // again: told the same one
  await expect.poll(() => seen.links).toEqual([LINK, LINK]);
  expect(seen.opened).toEqual([]);
  await expect(appPane(page)).toHaveCount(1);
});

test("a link clicked with a key held is left to the browser, as before", async ({ page }) => {
  const seen = await host(page, () => false);
  await openActor(page, CLAUDE);
  const link = await addLink(page);
  // the click as it reaches the link, after the page's own handling: whether the page took it, then put away here --
  // what the browser does with it (a tab of its own) varies (headless Chromium on Linux opens none)
  await link.evaluate((a) =>
    a.addEventListener("click", (ev) => {
      a.dataset.taken = String(ev.defaultPrevented);
      ev.preventDefault();
    }),
  );
  for (const key of [beside, "Shift", "Alt"] as const) {
    await link.evaluate((a) => delete a.dataset.taken);
    await link.click({ modifiers: [key] });
    await expect(link).toHaveAttribute("data-taken", "false");
  }
  expect(seen.opened).toEqual([]);
  await expect(appPane(page)).toHaveCount(0);
});

test("a page a panel asks for opens in an app beside it; its panel closed, that one is shown again", async ({
  page,
}) => {
  const seen = await host(page, () => false);
  let made = false; // the one the first page opened: in no task, no agent attached, the server's from then on
  const scribe = { id: KEY, app: "scribe", gatherer: GATHERER, folder: null, title: "Scribe", data: {} };
  // (as the apps' host reads them, and the list)
  await page.route("**/api/apps?gatherer=*", async (route) => {
    const got = await (await route.fetch()).json();
    if (made) got.instances.push(scribe);
    await route.fulfill({ json: got });
  });
  await listAppsAs(page, (got) => (made ? { ...got, instances: [...(got.instances as unknown[]), scribe] } : got));
  await page.route("**/api/apps/open", async (route) => {
    if (route.request().postDataJSON().app !== "scribe") return route.continue(); // the asking panel's own app
    seen.opened.push(route.request().postDataJSON());
    made = true;
    await route.fulfill({ json: scribe });
  });
  await openActor(page, CLAUDE);
  await raise(page, "open-url", { url: LINK });
  await expect(appPane(page)).toHaveCount(1);
  await expect.poll(() => seen.links).toEqual([LINK]); // told its panel, which asked its backend to open it
  expect(seen.opened).toEqual([expect.objectContaining({ app: "scribe", gatherer: GATHERER, folder: null })]);
  await raise(page, "open-url", { url: LINK }); // shown: told it
  await expect.poll(() => seen.links).toEqual([LINK, LINK]);
  await closePanel(page, appPane(page)); // the panel closed, the app still open
  await expect(appPane(page)).toHaveCount(0);
  await raise(page, "open-url", { url: LINK });
  await expect(appPane(page)).toHaveCount(1); // the same one shown again, no other made
  await expect.poll(() => seen.links).toEqual([LINK, LINK, LINK]);
  expect(seen.opened).toHaveLength(1);
  await expect(page).toHaveURL(/127\.0\.0\.1/);
});
