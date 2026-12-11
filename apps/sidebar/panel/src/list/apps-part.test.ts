// (DESIGN.md 44.8) The list's Apps part: every app open, an app with one window its row, an app's several under one
// line as the Dock has them -- folded, those shown -- and its closed line, grouped the same.
import { describe, expect, it } from "vitest";
import { buildList, type Node } from "./model";
import { appListedOf } from "../core/api/testing";
import { actor, app, ctxOf, gatherer, viewOf } from "./testing";

/** A node, as its key, and what is in it. */
function outline(n: Node): unknown {
  switch (n.kind) {
    case "fold":
      return [n.says, n.kids.map(outline)];
    case "app-kind":
      return [n.key, n.kids.map(outline)];
    default:
      return n.key;
  }
}

describe("the Apps part", () => {
  it("(44.8) lists an app with one window as its row, several under one line -- folded, those shown -- closed ones too", () => {
    const browser = (id: string, more: Record<string, unknown> = {}) =>
      app("g", id, { app: appListedOf("browser", { label: "Browser", panel: "panel/index.html" }), ...more });
    const done = actor("g", "done", { status: "closed", last: 5 }),
      gone = actor("g", "gone", { status: "closed", last: 4 });
    const ctx = ctxOf(
      {
        start_group: "g",
        gatherers: [gatherer("g", [done, gone])],
        tasks: {
          tasks: [
            { id: 1, name: null },
            { id: 2, name: null },
          ],
          tasked: { done: 1, "app:b3": 1, gone: 2, "app:b4": 2 },
        },
      },
      {
        apps: {
          g: [
            browser("b1", { title: "Shop" }),
            browser("b2", { title: "Docs" }),
            browser("b3"),
            browser("b4"),
            app("g", "n1"),
          ],
        },
      },
    );
    const m = buildList(ctx, viewOf({ appSelected: "b1" }));
    expect(m.apps!.rows.map(outline)).toEqual([["app-kind:browser", ["g/app:b1"]], "g/app:n1"]); // (b1 selected: in view)
    expect(m.apps!.rows[0]).toMatchObject({ n: 2, open: false, face: { id: "b2" }, status: null }); // (Docs first)
    expect(m.apps!.count).toBe(3);
    const open = viewOf({
      appKindsOpen: new Set(["browser", "closed:browser"]),
      foldOpen: { Closed: new Set(["apps"]), Saved: new Set() },
    });
    const all = buildList(ctx, open).apps!;
    expect(all.rows.map(outline)).toEqual([["app-kind:browser", ["g/app:b2", "g/app:b1"]], "g/app:n1"]);
    // its closed line: its apps whose agents are all closed, an app's several under their own line, kept open apart
    expect(outline(all.closed!)).toEqual(["2 closed", [["app-kind:closed:browser", ["g/task:1", "g/task:2"]]]]);
    const shut = buildList(ctx, viewOf({ foldOpen: { Closed: new Set(["apps"]), Saved: new Set() } })).apps!;
    expect(outline(shut.closed!)).toEqual(["2 closed", [["app-kind:closed:browser", []]]]);
  });
});
