// shared/keyed.ts: objects keyed by names, their keys in the order put in, as a Python dict keeps them -- where a plain
// object lists a name like "10" first -- through what reads them: JSON (dumps and JSON.stringify), Object.entries, a
// copy (`copied`), the sockets' and pipes' packing (`packed`), the home's patches.
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { unpack } from "@galaxia/protocol";
import { diff } from "../src/overview/patch.ts";
import { copied, isIndexName, isKeyed, keyed, packed } from "../src/shared/keyed.ts";
import { dumps } from "../src/shared/http_answers.ts";

describe("keyed objects", () => {
  it("list their keys in the order put in, as a dict: one put again keeps its place, one deleted and put goes last", () => {
    const o = keyed<number>([
      ["g", 1],
      ["10", 2],
      ["9", 3],
    ]);
    assert.deepEqual(Object.keys(o), ["g", "10", "9"]);
    o["10"] = 4;
    o.x = 5;
    assert.deepEqual(Object.keys(o), ["g", "10", "9", "x"]);
    delete o.g;
    o.g = 6;
    assert.deepEqual(Object.entries(o), [
      ["10", 4],
      ["9", 3],
      ["x", 5],
      ["g", 6],
    ]);
    assert.equal(JSON.stringify(o), '{"10":4,"9":3,"x":5,"g":6}');
    assert.equal(dumps({ a: o }), '{"a": {"10": 4, "9": 3, "x": 5, "g": 6}}');
    assert.ok(Object.hasOwn(o, "10") && "9" in o && o.x === 5 && isKeyed(o));
    assert.deepEqual(Object.keys({ "10": 1, g: 2, "9": 3 }), ["9", "10", "g"]); // (a plain object's order)
  });

  it("names an index as JavaScript does", () => {
    for (const k of ["0", "9", "10", "4294967294"]) assert.ok(isIndexName(k), k);
    for (const k of ["01", "-1", "1.5", "4294967295", "g", "", " 1"]) assert.ok(!isIndexName(k), k);
  });

  it("are copied with their order, as JSON copies a value", () => {
    const home = {
      titles: keyed([
        ["10", "Ten"],
        ["9", "Nine"],
        ["g", "Gee"],
      ]),
      when: NaN,
      gone: undefined,
      list: [1, undefined],
    };
    const copy = copied(home) as Record<string, unknown>;
    assert.deepEqual(Object.keys(copy.titles as object), ["10", "9", "g"]);
    assert.equal(JSON.stringify(copy), JSON.stringify(home));
    assert.notEqual(copy.titles, home.titles);
  });

  it("are packed with their order, each bytes value in its place", () => {
    const [value, blob] = packed({
      id: 2,
      value: {
        seen: keyed([
          ["10", 1],
          ["9", 2],
        ]),
        bytes: new Uint8Array([7, 8]),
      },
    });
    assert.equal(JSON.stringify(value), '{"id":2,"value":{"seen":{"10":1,"9":2},"bytes":{"$bytes":[0,2]}}}');
    assert.deepEqual([...(blob as Uint8Array)], [7, 8]);
    assert.deepEqual(unpack(JSON.parse(JSON.stringify(value)), blob as Uint8Array), {
      id: 2,
      value: { seen: { "10": 1, "9": 2 }, bytes: new Uint8Array([7, 8]) },
    });
    assert.deepEqual(packed({ a: 1 }), [{ a: 1 }, null]);
  });

  it("make the home's patches in their order", () => {
    const old = {
      seen: keyed([
        ["10", keyed([["a", 1]])],
        ["9", keyed([["b", 1]])],
        ["g", keyed([["c", 1]])],
      ]),
    };
    const now = {
      seen: keyed([
        ["10", keyed([["a", 2]])],
        ["9", keyed([["b", 2]])],
        ["g", keyed([["c", 2]])],
      ]),
    };
    assert.deepEqual(
      diff(old, now).map((c) => c.id),
      [["10"], ["9"], ["g"]],
    );
  });
});
