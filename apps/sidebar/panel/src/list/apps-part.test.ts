import { describe, expect, it } from "vitest";
import { buildList } from "./model";
import { appNoticesOf, noticeOf } from "../core/api/testing";
import { actor, app, ctxOf, gatherer, viewOf } from "./testing";

describe("app tasks in Agents", () => {
  it("shows a filed app's notification in Apps while its agent and folder show agent status", () => {
    const agent = actor("g", "own", { status: "idle" });
    const group = gatherer("g", [agent], {
      apps: { i1: appNoticesOf({ last: 50, notices: [noticeOf({ title: "New message" })] }) },
    });
    const model = buildList(
      ctxOf(
        {
          gatherers: [group],
          tree: { folders: [{ id: 1, parent: null, name: "App agents" }], filed: { own: 1, "app:i1": 1 } },
          tasks: { tasks: [{ id: 9, name: null }], tasked: { own: 9, "app:i1": 9 } },
        },
        { apps: { g: [app("g", "i1")] } },
      ),
      viewOf({ foldersOpen: new Set(["1"]) }),
    );

    expect(model.tasks[0]).toMatchObject({ kind: "task", status: ["notified", "Notification"] });
    expect(model.top[0]).toMatchObject({
      kind: "folder",
      tally: { notified: 0, idle: 1 },
      kids: [{ kind: "actor", status: ["idle", "Idle"] }],
    });
  });
});
