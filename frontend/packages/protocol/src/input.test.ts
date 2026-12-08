// (1.13) input.ts: a call's arguments checked against a tool's schema, for a tool the platform answers itself.
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { inputRefusal } from "./index.ts";

const SAY = {
  type: "object",
  required: ["text", "type"],
  properties: {
    text: { type: "string", pattern: "\\S" },
    type: { type: "string", enum: ["persistent_message", "progress_update"] },
  },
};

describe("inputRefusal", () => {
  it("lets through what the schema says, and what it says nothing of", () => {
    assert.equal(inputRefusal(SAY, { text: "hi", type: "progress_update" }), null);
    assert.equal(inputRefusal(SAY, { text: "hi", type: "progress_update", more: 1 }), null);
    assert.equal(
      inputRefusal({ type: "object", properties: { n: { type: "integer", unknownWord: 3 } } }, { n: 2 }),
      null,
    );
    assert.equal(inputRefusal(null, { x: 1 }), null);
  });

  it("names what is missing, of the wrong type, or not one of its values", () => {
    assert.equal(inputRefusal(SAY, { text: "hi" }), "type: required");
    assert.equal(inputRefusal(SAY, { text: 3, type: "progress_update" }), "text: string, not integer");
    assert.equal(
      inputRefusal(SAY, { text: "hi", type: "final" }),
      'type: one of "persistent_message", "progress_update", not "final"',
    );
    assert.equal(inputRefusal(SAY, "hi"), "object, not string");
  });

  it("refuses a string not of its pattern -- words that are only spaces -- and its lengths, by code point", () => {
    assert.equal(
      inputRefusal(SAY, { text: " \n", type: "progress_update" }),
      'text: " \\n" is not of the form /\\S/ (empty)',
    );
    const short = { type: "string", minLength: 2, maxLength: 3 };
    assert.equal(inputRefusal(short, "😀😀"), null);
    assert.equal(inputRefusal(short, "a"), "2 characters at least, not 1");
    assert.equal(inputRefusal(short, "abcd"), "3 characters at most, not 4");
  });

  it("checks numbers' bounds, a list's items, a const and no other property where it says so", () => {
    assert.equal(inputRefusal({ type: "number", minimum: 0, maximum: 1 }, 2), "1 at most");
    assert.equal(inputRefusal({ type: "array", items: { type: "string" } }, ["a", 1]), "[1]: string, not integer");
    assert.equal(inputRefusal({ const: "x" }, "y"), '"x", not "y"');
    const closed = { type: "object", properties: { a: {} }, additionalProperties: false };
    assert.equal(inputRefusal(closed, { a: 1, b: 2 }), "b: not one it takes (a)");
    assert.equal(
      inputRefusal({ type: "object", properties: { o: { type: "object", required: ["k"] } } }, { o: {} }),
      "o.k: required",
    );
  });
});
