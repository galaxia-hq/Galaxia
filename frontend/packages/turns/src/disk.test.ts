// What Chat's backend keeps of an agent on disk (disk.ts): a view of another FORMAT set aside beside it, never trimmed
// with the views kept, and let go of by a later start (step 36's D) -- those of the FORMAT read now kept.
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { describe, it } from "node:test";
import { dropSetAside, setAside, trimKept } from "./disk.ts";

describe("views kept on disk", () => {
  it("sets one of another FORMAT aside, trims none so, and lets go of them as a later start asks", () => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), "turns-disk-"));
    const g = path.join(root, "g");
    fs.mkdirSync(g);
    const write = (name: string, format: number) => fs.writeFileSync(path.join(g, name), `{"format":${format},"x":1}`);
    write("a.json", 11);
    write("b.json", 12);
    setAside(path.join(g, "a.json"));
    assert.deepEqual(fs.readdirSync(g).sort(), ["a.v11.json", "b.json"]);
    trimKept(root, 0); // (every view kept let go of -- the one set aside not among them)
    assert.deepEqual(fs.readdirSync(g), ["a.v11.json"]);
    write("c.json", 12);
    write("c.v12.json", 12); // (of the FORMAT read now: kept)
    assert.equal(dropSetAside(root, 12), 1);
    assert.deepEqual(fs.readdirSync(g).sort(), ["c.json", "c.v12.json"]);
    assert.equal(dropSetAside(path.join(root, "none"), 12), 0);
    fs.rmSync(root, { recursive: true, force: true });
  });
});
