// What Chat's backend keeps of an agent on disk, made lighter (agent.ts's `toJSON`); the FORMAT it was written in.
import fs from "node:fs";
import { WINDOW } from "./chat.ts";
import type { Carry, Head } from "./heads.ts";

/** What of a head its lighter form on disk keeps (`toJSON`): its message, what came with it, and when it ended. */
const BARE_HEAD = ["n", "row_id", "at", "text", "kind", "more", "end", "stopped", "sender"];

/** What is kept is lighter on disk (`toJSON`): of the earlier turns carried, all but the latest WINDOW hold their
 * messages alone (BARE_HEAD), as a first read's bare carry does -- most of a long session's kept bytes are its earlier
 * turns' replies -- and are read again from the events once the view is made (keep.ts's `fill`). */
export function lighter(carry: Carry | null): Carry | null {
  if (!carry || carry.bare) return carry;
  const k = Math.max(carry.bareBefore ?? 0, carry.heads.length - WINDOW);
  if (k <= 0) return carry;
  const heads = carry.heads.map((h, n) => {
    if (n >= k) return h;
    const out: Record<string, unknown> = { replies: [], now: null, last: null, calls: 0 };
    for (const key of BARE_HEAD) if (key in h) out[key] = (h as Record<string, unknown>)[key];
    if (!("more" in out)) out.more = [];
    return out as Head;
  });
  return { ...carry, heads, bareBefore: k };
}

/** The FORMAT a view kept on disk was written in (its first key, as `toJSON` writes it): null, none readable. */
export function keptFormat(file: string): number | null {
  try {
    const fd = fs.openSync(file, "r");
    try {
      const head = Buffer.alloc(32);
      const n = fs.readSync(fd, head, 0, head.length, 0);
      const m = /^\{"format":(\d+)[,}]/.exec(head.toString("utf8", 0, n));
      return m ? Number(m[1]) : null;
    } finally {
      fs.closeSync(fd);
    }
  } catch {
    return null;
  }
}

/** A view kept on disk in another FORMAT (one written before it changed) set aside beside it, not let go of: as
 * <agent>.v<its FORMAT>.json -- what a version that reads it again (a rollback) puts back, and none trims (`trimKept`). */
export function setAside(file: string): void {
  const format = keptFormat(file);
  if (format === null || !file.endsWith(".json")) return;
  try {
    fs.renameSync(file, `${file.slice(0, -".json".length)}.v${format}.json`);
  } catch {
    // (none there, or the folder not writable: it is written over in its place, as before)
  }
}

/** A view set aside (`setAside`): <agent>.v<FORMAT>.json. */
export const SET_ASIDE = /\.v\d+\.json$/;

/** Of the views kept on disk under `root` (<group>/<agent>.json), all but the `most` latest written let go of -- none
 * set aside (`setAside`). */
export function trimKept(root: string, most: number): void {
  const files: [string, number][] = [];
  for (const g of fs.readdirSync(root, { withFileTypes: true }))
    if (g.isDirectory())
      for (const f of fs.readdirSync(`${root}/${g.name}`))
        if (f.endsWith(".json") && !SET_ASIDE.test(f)) {
          const p = `${root}/${g.name}/${f}`;
          files.push([p, fs.statSync(p).mtimeMs]);
        }
  files.sort((a, b) => a[1] - b[1]);
  for (const [p] of files.slice(0, Math.max(0, files.length - most))) fs.rmSync(p, { force: true });
}
