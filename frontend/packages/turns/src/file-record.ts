// What a turn's files and commands are made into (galaxia/agents/view/files.py's _Turn and the end of its `_pass`,
// ported): each file the turn's calls touched, its sources -- the calls, each with what it did to it -- and every call
// in order; each change's lines counted, each file's lines cut to MAX_ROWS.
import { changed, plus, temporary } from "./file-lines.ts";
import { pySlice } from "./text.ts";
import type { Obj, Part } from "./types.ts";

export const MAX_ROWS = 4000; // the most lines one file shows in a turn
export const LINE_CHARS = 400; // the most of one line's text sent
/** The calls' shapes the files read by (harness_kit's Shape). */
export const SHAPE = { READ: "read", WRITE: "write", EDIT: "edit", PATCH: "patch", SHELL: "shell", SEARCH: "search" };

// ------------------------------------------------------------------ the turn

export interface Source extends Obj {
  via: string;
  kind: string;
  kinds: string[];
  error: boolean;
  call: Obj | null;
  blocks: Obj[];
  at: number | null;
}
export interface File {
  path: string;
  sources: Source[];
  kinds: Set<string>;
  git: Set<string>;
  created: boolean;
  changed?: [number, number] | null;
}

export class Rec {
  files = new Map<string, File>();
  commands: Obj[] = [];
  current: Obj | null = null;
  atCall: number | null = null;
  file(p: string): File {
    let f = this.files.get(p);
    if (!f) this.files.set(p, (f = { path: p, sources: [], kinds: new Set(), git: new Set(), created: false }));
    return f;
  }
  /** A call that touched `f` (files.py's _Turn.source): the same call again is one -- git's as it ran one apart. */
  source(f: File, via: string, kind: string, call: Obj | null, error: boolean, git = false): number {
    const last = f.sources.length ? f.sources[f.sources.length - 1] : null;
    (git ? f.git : f.kinds).add(kind);
    if (this.current !== null && !(this.current.files as string[]).includes(f.path))
      (this.current.files as string[]).push(f.path);
    if (last && last.call === call && !!last.git === git) {
      last.kinds = [...new Set([...last.kinds, kind])].sort();
      return f.sources.length - 1;
    }
    f.sources.push({
      via,
      kind,
      kinds: [kind],
      error,
      call,
      blocks: [],
      at: this.atCall,
      ...(git ? { git: true } : {}),
    });
    return f.sources.length - 1;
  }
  checked(f: File, src: number, checked: boolean | null, named: boolean): void {
    const s = f.sources[src];
    if (checked !== null) s.checked = s.checked === null || s.checked === undefined ? checked : !!s.checked && checked;
    else if (!("checked" in s)) s.checked = null;
    if (!named) s.unnamed = true;
  }
  static block(f: File, src: number, b: Obj): void {
    const blocks = f.sources[src].blocks;
    const last = blocks[blocks.length - 1];
    if (b.t === "hits" && last && last.t === "hits") (last.rows as unknown[]).push(...(b.rows as unknown[]));
    else blocks.push(b);
  }
}

/** A file a call read whose lines can't be told apart from the rest of its output (files.py's `_unsplit`). */
export function unsplit(shell: boolean, text: string): Obj {
  const t = (text || "").replace(/\n+$/, "");
  if (!t) return { t: "note", text: "read, but the output was empty" };
  const note = shell
    ? "the command's full output, with this file's lines somewhere in it"
    : "the call's full output, without line numbers";
  return { t: "output", note, lines: t.split("\n") };
}

export const viewOf = (p: Obj): Obj => {
  const v = p.view;
  return v && typeof v === "object" && !Array.isArray(v) ? (v as Obj) : {};
};
export const commandOf = (p: Obj): string => {
  const v = viewOf(p);
  return v.shape === SHAPE.SHELL ? String(v.command || "") : "";
};
export const shownOf = (r: Obj | null): string => String((r ? ("shown" in r ? r.shown : r.text) : "") || "");
export const firstLine = (command: string): string => command.split("\n")[0].replace(/^cd \S+ && /, "");
export const cut = (s: string, n: number): string => pySlice(s, n);

/** The files a harness's note gives the agent the lines of (files.py's `_loaded`): [[path, [[n, line]], how]]. */
export const loadedOf = (p: Part): [string, [number, string][], string][] =>
  ((((p.said || {}).detail || {}) as Obj).loaded as [string, [number, string][], string][]) || [];

/** A skill's instructions loaded (files.py's `_note` of kind "skill"): {name, args, text}; null for any other note. */
export function skillNote(p: Part, calls: Map<string, Part>): Obj | null {
  const read = (p.said || {}) as { kind?: string; detail?: Obj };
  if (read.kind !== "skill") return null;
  const said = (read.detail || {}) as Obj;
  if (!("instructions" in said)) return null;
  const by = p.loaded_by ? calls.get(p.loaded_by) : undefined;
  const given = by?.input;
  const inp = given && typeof given === "object" && !Array.isArray(given) ? (given as Obj) : {};
  const text = (k: string) => String((said[k] as string) || "");
  return {
    kind: "skill",
    name: text("name") || String((inp.skill as string) || ""),
    args: text("args") || String((inp.args as string) || ""),
    text: text("instructions"),
  };
}

/** The turn's files and commands as `files` gives them (files.py's `_pass`'s end): each source's lines counted, each
 * command's, each file's; the lines one file shows cut to MAX_ROWS. */
export function made(want: Rec): { files: Obj[]; commands: Obj[] } {
  const byCall = new Map<Obj, Obj>();
  for (const c of want.commands) if (c.call) byCall.set(c.call as Obj, c);
  const files: Obj[] = [];
  for (const f of want.files.values()) {
    for (const src of f.sources) {
      src.changed = changed(src.blocks);
      if (!src.git) f.changed = plus(f.changed ?? null, src.changed as [number, number] | null);
      const c = src.call !== null ? byCall.get(src.call) : undefined;
      if (c) {
        if (!src.git)
          c.changed = plus((c.changed as [number, number] | null | undefined) ?? null, src.changed as never);
        const key = src.git ? "git" : "did";
        const did = (c[key] ||= {}) as Record<string, string[]>;
        did[f.path] = [...new Set([...(did[f.path] || []), ...src.kinds])].sort();
      }
    }
    let room = MAX_ROWS;
    for (const src of f.sources)
      for (const b of src.blocks) {
        const key = b.t === "hits" ? "rows" : b.t === "lines" || b.t === "append" || b.t === "output" ? "lines" : null;
        if (key) {
          const list = b[key] as unknown[];
          b.cut = Math.max(0, list.length - room);
          b[key] = list.slice(0, room).map((x) => (typeof x === "string" ? cut(x, LINE_CHARS) : x));
          room = Math.max(0, room - (b[key] as unknown[]).length);
        }
      }
    files.push({
      path: f.path,
      kinds: [...f.kinds].sort(),
      git: [...f.git].sort(),
      created: f.created,
      changed: f.changed ?? null,
      temporary: temporary(f.path),
      sources: f.sources,
    });
  }
  return { files, commands: want.commands };
}
