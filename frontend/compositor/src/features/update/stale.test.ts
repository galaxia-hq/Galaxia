// A page older than its platform (./stale.ts): once its connection comes back after going, the script the platform's
// page loads now is compared with its own; another, and the page writes nothing of its layout from then on (the step-35
// update: a page of before emptied the user's task tabs from the converted list) and the update card asks to reload.
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import * as M from "../../core/model/layout";
import * as layout from "../../core/store/layout";
import { useChrome } from "../../core/store/chrome";
import { compare, connectionWent, markStale, scriptIn } from "./stale";
import { resetUpdate, useUpdate } from "./store";

const pageOf = (script: string) =>
  `<!doctype html><html><head><script type="module" crossorigin src="${script}"></script></head><body></body></html>`;
const kept = () => JSON.parse(localStorage.getItem(M.KEY) || "null");
const noWait = () => Promise.resolve();

describe("a page older than its platform", () => {
  beforeEach(() => {
    localStorage.clear();
    layout.resetLayout();
    resetUpdate();
    useChrome.setState({ about: false });
    document.head.innerHTML = '<script type="module" crossorigin src="/assets/index-old111.js"></script>';
  });
  afterEach(() => {
    document.head.innerHTML = "";
  });

  it("knows its own script, and the one a page loads", () => {
    expect(scriptIn(document)).toBe("/assets/index-old111.js");
    expect(scriptIn(new DOMParser().parseFromString(pageOf("/assets/index-new222.js"), "text/html"))).toBe(
      "/assets/index-new222.js",
    );
  });

  it("the platform serving the same script: nothing held, the layout kept as ever", () => {
    expect(compare(pageOf("/assets/index-old111.js"))).toBe(false);
    layout.startLayout(() => null);
    layout.update(M.open, "g\u0000t1");
    layout.persist();
    expect(kept().tabs[0].tasks).toEqual(["g\u0000t1"]);
    expect(useUpdate.getState().stale).toBe(false);
  });

  it("an old page meeting a new platform writes nothing of its layout from then on, and asks to reload", async () => {
    // the page's layout, kept: a tab of a task
    layout.startLayout(() => null);
    layout.update(M.open, "g\u0000t1");
    layout.persist();
    const before = localStorage.getItem(M.KEY);
    // the platform restarting: read as not answering, then answering with its new page
    const answers = [null, null, pageOf("/assets/index-new222.js")];
    await connectionWent(async () => answers.shift() ?? null, noWait);
    expect(useUpdate.getState().stale).toBe(true);
    expect(useUpdate.getState().open).toBe(true); // the update card...
    expect(useChrome.getState().about).toBe(true); // ...in the logo's menu, opened
    // what the old page then reads wrong of the new home (its task gone: its tab emptied), and any change: not kept
    layout.keysWith(() => []);
    layout.update(M.open, "g\u0000t2", true);
    layout.persist();
    expect(localStorage.getItem(M.KEY)).toBe(before);
    layout.keysWith((k) => [k]);
  });

  it("a page following an update it started: held, but no card -- it loads itself again once the update is done", () => {
    useUpdate.setState({ following: true });
    markStale();
    expect(useUpdate.getState().stale).toBe(true);
    expect(useUpdate.getState().open).toBe(false);
    expect(useChrome.getState().about).toBe(false);
  });

  it("a page not built (no script of its own) or a platform not read: nothing held", async () => {
    document.head.innerHTML = "";
    expect(compare(pageOf("/assets/index-new222.js"))).toBe(false);
    await connectionWent(async () => null, noWait);
    expect(useUpdate.getState().stale).toBe(false);
  });
});
