// What a room's operation has worked out on its way (DESIGN.md, step 15, 15.7's "Left": a large file's merge off the
// caller's thread): the computations a file's size makes slow -- a three-way merge (merge.ts), the edits that make a
// text hold another (change.ts), two lists of lines' opcodes (difflib.ts) -- each an Ask: strings in, data out, no I/O,
// no Yjs, so it can be answered anywhere (a worker thread: the structured clone carries an ask and its answer whole).
//
// A room's operation that needs one (base.ts's check, save, putDiskSteps; room.ts's settle, put, proposeSteps) is
// written as Steps: a generator that yields each Ask and is given its answer, and does everything else -- the document
// changed, the pages sent what changed, the file written -- itself, in order, between them. Run by
//
//   inline(steps)            each ask answered here, at once (`answer`): the Room's own methods (check, save, put,
//                            ...) -- the operation as it ran before, start to end, synchronously
//   answered(steps, answer)  each ask answered by `answer`, as the caller will -- its value at once, or a promise of it
//                            (a worker's answer): the steps then go on as it comes -> what the operation answers, at
//                            once where every answer was, else a promise of it. Meanwhile the room is the caller's to
//                            keep: no other operation of it may run until the promise settles (the platform's docs/
//                            runs each room's operations one at a time)
//
// Whichever way it is answered, the operation does the same, step by step: the answers are the same.
import { edits, type Edit } from "./change.ts";
import { SequenceMatcher, type Opcode } from "./difflib.ts";
import { merge, type Merged, type Range } from "./merge.ts";

/** A computation an operation asks for: its arguments, by what it is. */
export type Ask =
  | { merge: [base: string, mine: string, theirs: string, guard: Range[], held: Range[], theirsWins: boolean] }
  | { edits: [old: string, now: string] }
  | { opcodes: [a: string[], b: string[]] };

/** An operation of a room, step by step: each Ask yielded, given its answer; its own answer returned at the end. */
export type Steps<T> = Generator<Ask, T, unknown>;

/** What answers an Ask: its value, or a promise of it. */
export type Answer = (ask: Ask) => unknown;

/** The ask answered, here: merge.ts's `merge`, change.ts's `edits`, or SequenceMatcher's opcodes (autojunk off, as
 * every caller asks them). */
export function answer(ask: Ask): unknown {
  if ("merge" in ask) return merge(...ask.merge);
  if ("edits" in ask) return edits(...ask.edits);
  return new SequenceMatcher(null, ask.opcodes[0], ask.opcodes[1], false).getOpcodes();
}

/** How much an ask has to go through: the characters of the texts or lines it is given -- what its time grows with. */
export function size(ask: Ask): number {
  if ("merge" in ask) return ask.merge[0].length + ask.merge[1].length + ask.merge[2].length;
  if ("edits" in ask) return ask.edits[0].length + ask.edits[1].length;
  let n = 0;
  for (const line of ask.opcodes[0]) n += line.length;
  for (const line of ask.opcodes[1]) n += line.length;
  return n;
}

// -- the asks, as Steps yield them

/** merge.ts's `merge`, asked. */
export function* merged(
  base: string,
  mine: string,
  theirs: string,
  guard: readonly Range[] = [],
  held: readonly Range[] = [],
  theirsWins = false,
): Steps<Merged> {
  return (yield { merge: [base, mine, theirs, [...guard], [...held], theirsWins] }) as Merged;
}

/** SequenceMatcher(null, a, b, false)'s opcodes, asked. */
export function* opcodes(a: string[], b: string[]): Steps<Opcode[]> {
  return (yield { opcodes: [a, b] }) as Opcode[];
}

/** What makes `old` hold `now` (change.ts's `edits`), asked -- none for the same text. */
export function* changes(old: string, now: string): Steps<Edit[]> {
  if (old === now) return [];
  return (yield { edits: [old, now] }) as Edit[];
}

// -- running steps

type Outcome = { value: unknown } | { err: unknown };

/** The steps run, each ask answered here (`answer`) -> what the operation answers. */
export function inline<T>(steps: Steps<T>): T {
  return answered(steps, answer) as T;
}

/** The steps run, each ask answered by `answer` -> what the operation answers: at once while every answer comes at
 * once; from the first promise on, a promise (module doc). An answer that fails is thrown into the steps, where they
 * asked it. */
export function answered<T>(steps: Steps<T>, answerIt: Answer): T | Promise<T> {
  let got: Outcome = { value: undefined };
  for (;;) {
    const next = "err" in got ? steps.throw(got.err) : steps.next(got.value);
    if (next.done) return next.value;
    try {
      const value = answerIt(next.value);
      if (value instanceof Promise) return later(steps, value, answerIt);
      got = { value };
    } catch (err) {
      got = { err };
    }
  }
}

async function later<T>(steps: Steps<T>, first: Promise<unknown>, answerIt: Answer): Promise<T> {
  let got: Outcome = await first.then(
    (value) => ({ value }),
    (err: unknown) => ({ err }),
  );
  for (;;) {
    const next = "err" in got ? steps.throw(got.err) : steps.next(got.value);
    if (next.done) return next.value;
    try {
      got = { value: await answerIt(next.value) };
    } catch (err) {
      got = { err };
    }
  }
}
