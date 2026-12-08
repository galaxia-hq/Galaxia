// (step 36's 3a) A view's stream as what changed: each patch, taken on the view of its base, makes the view whole --
// field by field, turn by turn, a turn's replies grown -- and one that does not fit is refused, never half taken.
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { PatchError, Patches, patched, type Frame } from "./patch.ts";
import type { Obj } from "./types.ts";

const turn = (n: number, replies: unknown[], more: Obj = {}): Obj => ({ n, text: `t${n}`, replies, ...more });
const view = (turns: Obj[], more: Obj = {}): Obj => ({
  turns,
  turns_from: 0,
  turns_count: turns.length,
  current: { state: "idle" },
  ...more,
});

/** The views a stream's frames make, each taken on the one before, as a pane takes them. */
function taken(frames: (Frame | null)[]): Obj[] {
  const out: Obj[] = [];
  let at: { seq: number; view: Obj } | null = null;
  for (const f of frames) {
    if (!f) continue;
    if ("view" in f) at = { seq: f.seq, view: f.view };
    else {
      assert.equal(f.patch.base, at!.seq);
      at = { seq: f.patch.seq, view: patched(at!.view, f.patch) };
    }
    out.push(at.view);
  }
  return out;
}

describe("a view's stream as what changed", () => {
  it("makes each view whole again: a field, a reply grown, a turn come, a turn's head, a field gone", () => {
    const views = [
      view([turn(0, [{ kind: "text", text: "a" }]), turn(1, [{ kind: "text", text: "b" }])]),
      view([turn(0, [{ kind: "text", text: "a" }]), turn(1, [{ kind: "text", text: "b" }, { kind: "thinking" }])], {
        current: { state: "working" },
      }),
      view([turn(0, [{ kind: "text", text: "a" }]), turn(1, [{ kind: "text", text: "b!" }, { kind: "thinking" }])]),
      view([turn(0, [{ kind: "text", text: "a" }]), turn(1, [{ kind: "text", text: "b!" }], { end: 9 }), turn(2, [])], {
        opening: { text: "x" },
      }),
      view([turn(0, [{ kind: "text", text: "a" }]), turn(1, [{ kind: "text", text: "b!" }], { end: 9 }), turn(2, [])]),
    ];
    const p = new Patches();
    const frames = views.map((v) => p.next(v));
    assert.ok(frames[0] && "view" in frames[0]);
    for (const f of frames.slice(1)) assert.ok(f && "patch" in f);
    const grown = frames[1] as { patch: { grew?: { keep: number; more: unknown[] }; from: number } };
    assert.deepEqual([grown.patch.from, grown.patch.grew], [1, { keep: 1, more: [{ kind: "thinking" }] }]);
    assert.deepEqual(
      taken(frames).map((v) => JSON.stringify(v)),
      views.map((v) => JSON.stringify(v)),
    );
    assert.equal(p.next(views[4]), null); // (nothing changed: nothing sent)
  });

  it("sends the view whole where its window moved", () => {
    const p = new Patches();
    p.next(view([turn(0, [])]));
    const f = p.next({ ...view([turn(1, [])]), turns_from: 1 });
    assert.ok(f && "view" in f && f.seq === 2);
  });

  it("refuses a patch that does not fit its view, the view taken on left as it was", () => {
    const p = new Patches();
    const first = p.next(
      view([
        turn(0, [
          { kind: "text", text: "a" },
          { kind: "text", text: "b" },
        ]),
      ]),
    ) as { view: Obj };
    const next = p.next(
      view([
        turn(0, [
          { kind: "text", text: "a" },
          { kind: "text", text: "b" },
          { kind: "text", text: "c" },
        ]),
      ]),
    ) as {
      patch: Parameters<typeof patched>[1];
    };
    const other = view([turn(0, [{ kind: "text", text: "a" }])]); // (not its base: one reply fewer)
    const before = JSON.stringify(other);
    assert.throws(() => patched(other, next.patch), PatchError);
    assert.equal(JSON.stringify(other), before);
    assert.throws(() => patched(view([]), next.patch), PatchError);
    assert.deepEqual(patched(first.view, next.patch).turns, [
      turn(0, [
        { kind: "text", text: "a" },
        { kind: "text", text: "b" },
        { kind: "text", text: "c" },
      ]),
    ]);
  });
});
