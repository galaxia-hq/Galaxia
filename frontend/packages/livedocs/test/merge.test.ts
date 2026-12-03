// The merge's own cases (tests/test_platform_editor.py's ChangeTest and MergeTest, ported), and difflib's examples:
// `change` (a Yjs text made to hold another, by what differs), `merge` (three ways, by line, as version control merges)
// and SequenceMatcher (Python's, exactly: tests/test_livedocs_parity.py holds it to Python's on a corpus).
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import * as Y from "yjs";
import { change } from "../src/change.ts";
import { SequenceMatcher } from "../src/difflib.ts";
import { merge, type Range } from "../src/merge.ts";
import { lines, points, repr } from "../src/text.ts";

/** A seeded random (mulberry32). */
function random(seed: number): () => number {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = seed;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

describe("SequenceMatcher", () => {
  it("finds difflib's blocks and opcodes for its doc's examples", () => {
    const blocks = (a: string, b: string, autojunk = true) =>
      new SequenceMatcher(null, Array.from(a), Array.from(b), autojunk).getMatchingBlocks();
    assert.deepEqual(blocks("abxcd", "abcd"), [
      [0, 0, 2],
      [3, 2, 2],
      [5, 4, 0],
    ]);
    const m = new SequenceMatcher(null, Array.from(" abcd"), Array.from("abcd abcd"));
    assert.deepEqual(m.findLongestMatch(0, 5, 0, 9), [0, 4, 5]);
    const junk = new SequenceMatcher((x) => x === " ", Array.from(" abcd"), Array.from("abcd abcd"));
    assert.deepEqual(junk.findLongestMatch(0, 5, 0, 9), [1, 0, 4]);
    assert.deepEqual(new SequenceMatcher(null, Array.from("qabxcd"), Array.from("abycdf")).getOpcodes(), [
      ["delete", 0, 1, 0, 0],
      ["equal", 1, 3, 0, 2],
      ["replace", 3, 4, 2, 3],
      ["equal", 4, 6, 3, 5],
      ["insert", 6, 6, 5, 6],
    ]);
  });

  it("leaves an element of more than 1% + 1 of a long b out of its anchors, with autojunk", () => {
    const b = [...Array(300)].map((_, i) => (i % 2 ? "x" : `line ${i}`));
    const on = new SequenceMatcher(null, ["x", "x"], b, true);
    assert.ok(on.bpopular.has("x"));
    assert.deepEqual(on.getMatchingBlocks(), [[2, 300, 0]]); // "x" anchors nothing
    const off = new SequenceMatcher(null, ["x", "x"], b, false);
    assert.equal(off.bpopular.size, 0);
    assert.deepEqual(off.getMatchingBlocks()[0], [0, 1, 1]);
  });
});

describe("change", () => {
  const check = (old: string, now: string) => {
    const doc = new Y.Doc();
    const text = doc.getText("t");
    text.insert(0, old);
    change(text, now);
    assert.equal(text.toString(), now);
  };

  it("makes the text exactly the new one", () => {
    for (const [old, now] of [
      ["a😀b\nline two\nline three\n", "a😀b\nline 2 😀\n"],
      ["x\r\ny\r\n", "x\r\nz\r\ny\r\n"],
      ["", "new\n"],
      ["gone\n", ""],
      ["é\nü\n", "é\nüü\nnew\n"],
      ["same\n", "same\n"],
    ])
      check(old, now);
  });

  it("makes random texts of wide characters", () => {
    const rng = random(7);
    const alphabet = Array.from("ab\n😀é ");
    const text = () =>
      [...Array(Math.floor(rng() * 31))].map(() => alphabet[Math.floor(rng() * alphabet.length)]).join("");
    for (let i = 0; i < 500; i++) check(text(), text());
  });

  it("leaves lines alone that keep what was typed in them", () => {
    // a change elsewhere does not touch a line: an edit made in it meanwhile, by another, stays
    const base = new Y.Doc();
    base.getText("text").insert(0, "one\ntwo\nthree\n");
    const page = new Y.Doc();
    const disk = new Y.Doc();
    Y.applyUpdate(page, Y.encodeStateAsUpdate(base));
    Y.applyUpdate(disk, Y.encodeStateAsUpdate(base));
    page.getText("text").insert("one\ntw".length, "(o)");
    change(disk.getText("text"), "one\ntwo\nTHREE\n");
    Y.applyUpdate(page, Y.encodeStateAsUpdate(disk));
    assert.equal(page.getText("text").toString(), "one\ntw(o)o\nTHREE\n");
  });
});

describe("merge", () => {
  const BASE = "a\nb\nc\nd\ne\n";
  const check = (mine: string, theirs: string, merged: string, conflicts: [string, string][] = []) => {
    const got = merge(BASE, mine, theirs);
    assert.equal(got.text, merged);
    assert.deepEqual(
      got.conflicts.map(([s, e, , t]) => [got.text.slice(s, e), t]),
      conflicts,
    );
  };
  const found = (text: string, conflicts: ReturnType<typeof merge>["conflicts"]) =>
    conflicts.map(([s, e, , t, zone]) => [text.slice(s, e), t, zone]);

  it("keeps changes to different lines, both", () => {
    check("A\nb\nc\nd\ne\n", "a\nb\nc\nD\ne\n", "A\nb\nc\nD\ne\n");
    check("a\nB\nc\nd\ne\n", "a\nb\nC\nd\ne\n", "a\nB\nC\nd\ne\n"); // side by side too
  });

  it("makes no conflict of the same change", () => {
    check("a\nX\nc\nd\ne\n", "a\nX\nc\nd\ne\n", "a\nX\nc\nd\ne\n");
  });

  it("makes a conflict of a line changed on both sides differently, mine kept", () => {
    check("a\nb\nMINE\nd\ne\n", "a\nb\nTHEIRS\nd\ne\n", "a\nb\nMINE\nd\ne\n", [["MINE\n", "THEIRS\n"]]);
    check("a\nb\nMINE\nd\ne\n", "a\nb\nd\ne\n", "a\nb\nMINE\nd\ne\n", [["MINE\n", ""]]); // deleted there
    check(BASE + "mine\n", BASE + "theirs\n", BASE + "mine\n", [["mine\n", "theirs\n"]]);
  });

  it("makes a conflict of lines guarded when theirs changes them", () => {
    const got = merge(BASE, BASE, "a\nB\nc\nd\nE\n", [[1, 2]]);
    assert.equal(got.text, "a\nb\nc\nd\nE\n"); // unguarded: merged
    assert.deepEqual(found(got.text, got.conflicts), [["b\n", "B\n", true]]);
  });

  it("makes a conflict of lines put in inside a guarded range, not at its edges", () => {
    const inside = merge(BASE, BASE, "a\nb\nNEW\nc\nd\ne\n", [[1, 3]]);
    assert.equal(inside.text, BASE);
    assert.deepEqual(
      inside.conflicts.map(([, , , t, zone]) => [t, zone]),
      [["NEW\n", true]],
    );
    for (const theirs of ["a\nNEW\nb\nc\nd\ne\n", "a\nb\nc\nNEW\nd\ne\n"]) {
      // just before it, just after it
      const got = merge(BASE, BASE, theirs, [[1, 3]]);
      assert.deepEqual([got.text, got.conflicts], [theirs, []]);
    }
  });

  it("merges a change beside a guarded line mine changed", () => {
    const mine = "a\nb\nMINE\nd\ne\n"; // mine's line 2, guarded
    let got = merge(BASE, mine, "a\nb\nc\nNEW\nd\ne\n", [[2, 3]]);
    assert.deepEqual([got.text, got.conflicts], ["a\nb\nMINE\nNEW\nd\ne\n", []]);
    got = merge(BASE, mine, "a\nb\nc\nd\nE\n", [[2, 3]]);
    assert.deepEqual([got.text, got.conflicts], ["a\nb\nMINE\nd\nE\n", []]);
  });

  it("finds a guarded line after lines mine put in before it", () => {
    const mine = "a\nNEW1\nNEW2\nb\nc\nd\ne\n"; // base's c is mine's line 4, guarded
    const guard: Range[] = [
      [1, 3],
      [4, 5],
    ];
    const got = merge(BASE, mine, "a\nb\nC\nd\ne\n", guard);
    assert.deepEqual(found(got.text, got.conflicts), [["c\n", "C\n", true]]);
  });

  it("guards mine's lines, not base's", () => {
    const mine = "TOP\n" + BASE; // a line put in here: base's line 1 is mine's 2
    const got = merge(BASE, mine, "a\nB\nc\nd\ne\n", [[2, 3]]);
    assert.deepEqual(
      got.conflicts.map(([s, e, , t]) => [got.text.slice(s, e), t]),
      [["b\n", "B\n"]],
    );
  });

  it("counts what only mine has", () => {
    assert.equal(merge(BASE, "a\nB\nc\nd\ne\n", BASE).kept, 1);
    assert.equal(merge(BASE, BASE, "a\nB\nc\nd\ne\n").kept, 0);
  });
});

describe("text as Python has it", () => {
  it("cuts lines at every end str.splitlines knows", () => {
    assert.deepEqual(lines("a\nb\r\nc\rd\x0be\x0cf\x1cg\x85h i j"), [
      "a\n",
      "b\r\n",
      "c\r",
      "d\x0b",
      "e\x0c",
      "f\x1c",
      "g\x85",
      "h ",
      "i ",
      "j",
    ]);
    assert.deepEqual(lines(""), []);
    assert.deepEqual(lines("x\n"), ["x\n"]);
  });

  it("counts code points and quotes as repr", () => {
    assert.equal(points("a😀é"), 3);
    assert.equal(repr("sometimes"), "'sometimes'");
    assert.equal(repr("it's"), '"it\'s"');
  });
});
