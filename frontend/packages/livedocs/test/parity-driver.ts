// The parity corpus's TypeScript side (tests/test_livedocs_parity.py runs it: `node --experimental-strip-types
// test/parity-driver.ts < cases.json`): each case of the corpus made by this library, as Python's livedocs.py and
// difflib make it there -- read from stdin as one JSON array, answered on stdout as one, case by case:
//
//   {"opcodes": [a, b], "autojunk": bool, "junk": "blank"?}   difflib.SequenceMatcher(isjunk, a, b, autojunk)'s
//                                                           opcodes and matching blocks (a, b: lists of strings, or
//                                                           strings -- compared by code points, as Python's str)
//   {"merge": [base, mine, theirs], "guard": [[s, e]...], "held": [...], "theirs_wins": bool}
//                                                           merge()'s text, its conflicts -- their start and end
//                                                           counted in code points, as Python counts them -- and kept
import { SequenceMatcher } from "../src/difflib.ts";
import { merge } from "../src/merge.ts";

type Case = Record<string, unknown>;

/** A UTF-16 position in `text` as a count of code points. */
function points(text: string, at: number): number {
  return Array.from(text.slice(0, at)).length;
}

function one(c: Case): unknown {
  if (c.opcodes) {
    const [x, y] = c.opcodes as [unknown, unknown];
    const seq = (v: unknown) => (typeof v === "string" ? Array.from(v) : (v as string[]));
    const junk = c.junk === "blank" ? (s: string) => s.trim() === "" : null;
    const m = new SequenceMatcher(junk, seq(x), seq(y), c.autojunk !== false);
    return { opcodes: m.getOpcodes(), blocks: m.getMatchingBlocks() };
  }
  const [base, mine, theirs] = c.merge as [string, string, string];
  const got = merge(
    base,
    mine,
    theirs,
    (c.guard as [number, number][]) ?? [],
    (c.held as [number, number][]) ?? [],
    !!c.theirs_wins,
  );
  return {
    text: got.text,
    conflicts: got.conflicts.map(([s, e, was, now, zone]) => [
      points(got.text, s),
      points(got.text, e),
      was,
      now,
      zone,
    ]),
    kept: got.kept,
  };
}

const chunks: Buffer[] = [];
for await (const chunk of process.stdin) chunks.push(chunk as Buffer);
const cases = JSON.parse(Buffer.concat(chunks).toString("utf8")) as Case[];
process.stdout.write(JSON.stringify(cases.map(one)));
