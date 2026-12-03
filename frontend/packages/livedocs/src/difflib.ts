// Python's difflib.SequenceMatcher (CPython 3.13's Lib/difflib.py), ported exactly: the same matching blocks and
// opcodes for the same two sequences -- its junk (`isjunk`), its "popular" elements (`autojunk`: in a `b` of 200 or more,
// an element found more than 1% + 1 times is no anchor of a match) and its order of looking all kept, so a merge made
// with it draws its lines and conflicts where the Python server drew them (DESIGN.md, step 15, choice 8).
//
//   new SequenceMatcher(isjunk, a, b, autojunk)   a and b, each a sequence of elements compared by === and kept in a
//                                                 Map (lines, or a text's code points: Array.from(text) -- Python's
//                                                 str compares code points, JavaScript's UTF-16 units)
//   .findLongestMatch(alo, ahi, blo, bhi)          [i, j, size]: the longest junk-free match, the earliest in a, then in
//                                                 b, extended by junk at either end
//   .getMatchingBlocks()                           [i, j, size]... non-adjacent, ascending, ending [len(a), len(b), 0]
//   .getOpcodes()                                  [tag, i1, i2, j1, j2]... how to make a b: "replace", "delete",
//                                                 "insert", "equal"
//
// Python keeps `j2len`, the lengths of the matches ending at each b[j], in a dict a row of a; here two typed arrays,
// each row's entries cleared after it: the same lengths, read in the same order.

export type Match = [a: number, b: number, size: number];
export type Tag = "replace" | "delete" | "insert" | "equal";
export type Opcode = [tag: Tag, i1: number, i2: number, j1: number, j2: number];

/** The first index of `list` (ascending) at or past `lo`. */
function from(list: readonly number[], lo: number): number {
  let low = 0;
  let high = list.length;
  while (low < high) {
    const mid = (low + high) >> 1;
    if (list[mid] < lo) low = mid + 1;
    else high = mid;
  }
  return low;
}

export class SequenceMatcher<T> {
  readonly a: readonly T[];
  readonly b: readonly T[];
  readonly autojunk: boolean;
  /** b's elements -> where each is in b, ascending: junk and popular ones left out */
  readonly b2j = new Map<T, number[]>();
  readonly bjunk = new Set<T>();
  readonly bpopular = new Set<T>();
  #matching: Match[] | null = null;
  #opcodes: Opcode[] | null = null;
  /** j2len and newj2len, each indexed j + 1 (so that b[-1]'s, always 0, is index 0) */
  #lengths: [Int32Array, Int32Array];

  constructor(isjunk: ((x: T) => boolean) | null, a: readonly T[], b: readonly T[], autojunk = true) {
    this.a = a;
    this.b = b;
    this.autojunk = autojunk;
    this.#lengths = [new Int32Array(b.length + 2), new Int32Array(b.length + 2)];
    this.#chainB(isjunk);
  }

  #chainB(isjunk: ((x: T) => boolean) | null): void {
    const b = this.b;
    const b2j = this.b2j;
    for (let i = 0; i < b.length; i++) {
      const indices = b2j.get(b[i]);
      if (indices) indices.push(i);
      else b2j.set(b[i], [i]);
    }
    if (isjunk) {
      for (const elt of b2j.keys()) if (isjunk(elt)) this.bjunk.add(elt);
      for (const elt of this.bjunk) b2j.delete(elt);
    }
    const n = b.length;
    if (this.autojunk && n >= 200) {
      const ntest = Math.floor(n / 100) + 1;
      for (const [elt, idxs] of b2j) if (idxs.length > ntest) this.bpopular.add(elt);
      for (const elt of this.bpopular) b2j.delete(elt);
    }
  }

  /** The longest matching block in a[alo:ahi] and b[blo:bhi] (difflib's find_longest_match, its doc's rules): of the
   * longest junk-free matches, the one that starts earliest in a, and of those the earliest in b; then extended by
   * matching non-junk (popular) elements at either end, then by junk. */
  findLongestMatch(alo = 0, ahi: number = this.a.length, blo = 0, bhi: number = this.b.length): Match {
    const { a, b, b2j, bjunk } = this;
    let besti = alo;
    let bestj = blo;
    let bestsize = 0;
    let [j2len, newj2len] = this.#lengths;
    let set: number[] = []; // the entries j2len holds
    let newSet: number[] = [];
    for (let i = alo; i < ahi; i++) {
      const js = b2j.get(a[i]);
      if (js) {
        for (let n = from(js, blo); n < js.length; n++) {
          const j = js[n];
          if (j >= bhi) break;
          const k = j2len[j] + 1; // j2len.get(j - 1, 0) + 1
          newj2len[j + 1] = k;
          newSet.push(j + 1);
          if (k > bestsize) {
            besti = i - k + 1;
            bestj = j - k + 1;
            bestsize = k;
          }
        }
      }
      for (const x of set) j2len[x] = 0;
      set.length = 0;
      [j2len, newj2len] = [newj2len, j2len];
      [set, newSet] = [newSet, set];
    }
    for (const x of set) j2len[x] = 0;
    while (besti > alo && bestj > blo && !bjunk.has(b[bestj - 1]) && a[besti - 1] === b[bestj - 1]) {
      besti--;
      bestj--;
      bestsize++;
    }
    while (
      besti + bestsize < ahi &&
      bestj + bestsize < bhi &&
      !bjunk.has(b[bestj + bestsize]) &&
      a[besti + bestsize] === b[bestj + bestsize]
    )
      bestsize++;
    while (besti > alo && bestj > blo && bjunk.has(b[bestj - 1]) && a[besti - 1] === b[bestj - 1]) {
      besti--;
      bestj--;
      bestsize++;
    }
    while (
      besti + bestsize < ahi &&
      bestj + bestsize < bhi &&
      bjunk.has(b[bestj + bestsize]) &&
      a[besti + bestsize] === b[bestj + bestsize]
    )
      bestsize++;
    return [besti, bestj, bestsize];
  }

  /** The matching blocks, each [i, j, n]: a[i:i+n] is b[j:j+n], ascending, none adjacent to the next, the last [len(a),
   * len(b), 0] -- found as difflib finds them, a queue of the ranges still to look at (no recursion). */
  getMatchingBlocks(): Match[] {
    if (this.#matching) return this.#matching;
    const la = this.a.length;
    const lb = this.b.length;
    const queue: [number, number, number, number][] = [[0, la, 0, lb]];
    const blocks: Match[] = [];
    while (queue.length) {
      const [alo, ahi, blo, bhi] = queue.pop()!;
      const x = this.findLongestMatch(alo, ahi, blo, bhi);
      const [i, j, k] = x;
      if (k) {
        blocks.push(x);
        if (alo < i && blo < j) queue.push([alo, i, blo, j]);
        if (i + k < ahi && j + k < bhi) queue.push([i + k, ahi, j + k, bhi]);
      }
    }
    blocks.sort((p, q) => p[0] - q[0] || p[1] - q[1] || p[2] - q[2]);
    let i1 = 0;
    let j1 = 0;
    let k1 = 0;
    const nonAdjacent: Match[] = [];
    for (const [i2, j2, k2] of blocks) {
      if (i1 + k1 === i2 && j1 + k1 === j2) k1 += k2;
      else {
        if (k1) nonAdjacent.push([i1, j1, k1]);
        i1 = i2;
        j1 = j2;
        k1 = k2;
      }
    }
    if (k1) nonAdjacent.push([i1, j1, k1]);
    nonAdjacent.push([la, lb, 0]);
    this.#matching = nonAdjacent;
    return nonAdjacent;
  }

  /** How to make a b: [tag, i1, i2, j1, j2]... -- "replace" a[i1:i2] by b[j1:j2], "delete" a[i1:i2], "insert"
   * b[j1:j2] at a[i1], "equal" -- the first starting at 0, 0, each where the last ended. */
  getOpcodes(): Opcode[] {
    if (this.#opcodes) return this.#opcodes;
    let i = 0;
    let j = 0;
    const answer: Opcode[] = [];
    for (const [ai, bj, size] of this.getMatchingBlocks()) {
      let tag: Tag | "" = "";
      if (i < ai && j < bj) tag = "replace";
      else if (i < ai) tag = "delete";
      else if (j < bj) tag = "insert";
      if (tag) answer.push([tag, i, ai, j, bj]);
      i = ai + size;
      j = bj + size;
      if (size) answer.push(["equal", ai, i, bj, j]);
    }
    this.#opcodes = answer;
    return answer;
  }
}
