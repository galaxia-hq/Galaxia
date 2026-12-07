// A turn's files and commands (galaxia/agents/view/files.py's `_pass` for one turn, ported: DESIGN.md "Step 11b: the plan",
// phase 3): for each file the turn's calls touched, the calls that touched it and what each did -- the lines it read,
// the matches it found, what it changed, at the lines where -- and every call it made, in order, with the files it
// touched. Made of the turn's events as the agent layer reads them (agents.events with the session's directory, `cwd`):
// each call's and result's `files` (events.py's `_read`: readings.py's call_reading, result_reading -- what a command,
// a patch or a script says, read by harness_kit), and each file touch's record with its `reading` (what git did then).
// What the turn's files show is made here: which lines were seen of a file, where an edit not checked on disk falls
// among them, how a change is counted, what is cut.
//
//   filesOf(evs, touches, want, ask)   {files, commands}: of the turn `want`'s events, as files.py's `files` gives a
//                                      turn's (its doc)
//
// What it knows of a file's lines (for an edit ag's hook did not check: placed among them) is what the turn's own
// events read and wrote of it, and the notes stored just ahead of its message -- not the whole session's, as files.py
// carried them (a 140 MB pickle on a long session): an edit of a file seen only in an earlier turn is shown not
// placed (its `at` null).
import { place, runs, Sheet } from "./file-lines.ts";
import type { CallFiles, ResultFiles, Touch } from "./file-readings.ts";
import {
  commandOf,
  cut,
  firstLine,
  LINE_CHARS,
  loadedOf,
  made,
  MAX_ROWS,
  Rec,
  SHAPE,
  shownOf,
  skillNote,
  unsplit,
  viewOf,
  type File,
} from "./file-record.ts";
import type { Ev } from "./heads.ts";
import { callView, COMMAND_OUTPUT } from "./parts.ts";
import { strip } from "./text.ts";
import type { Obj, Part } from "./types.ts";

export const CONTEXT = 2; // the lines known around a change shown with it
export const GIT_WINDOW = 600.0; // seconds: how long ag's watcher keeps a change it saw
export const SAME_ANSWER = 1.0; // seconds: calls of one session stored this close were made in one answer
const TOUCH_KINDS: Record<string, string> = {
  read: "read",
  hit: "hit",
  created: "write",
  modified: "edit",
  deleted: "delete",
};
const CHANGING = new Set(["created", "modified", "deleted"]);

export interface FilesAsk {
  /** the events of the turn wanted: the notes stored just ahead of its message, its own, the next turn's message (its
   * notes ahead are that turn's), and the results of its calls that came later -- `wanted` its first event's index */
  evs: Ev[];
  start: number;
  /** where the next turn begins among `evs` (its message), if they hold it */
  next: number | null;
  touches: Touch[];
  /** filled with the files whose lines known were looked at for a change of the turn's (one ag's hook did not check,
   * its call over): known better from the turns before (`turnFiles`) */
  needs?: Set<string>;
}

/** The turn's files and commands (module doc; files.py's `_pass` with its turn kept in full): {files, commands}. */
export function filesOf(ask: FilesAsk): { files: Obj[]; commands: Obj[] } {
  const { evs, start, next } = ask;
  const known = new Map<string, Sheet>();
  const knows = (p: string): Sheet => {
    let s = known.get(p);
    if (!s) known.set(p, (s = new Sheet()));
    return s;
  };
  const touched = new Map<string, Touch[]>();
  for (const t of ask.touches) {
    if (!touched.has(t.call)) touched.set(t.call, []);
    touched.get(t.call)!.push(t);
  }
  const rec = new Rec();
  const want = (i: number) => i >= start && (next === null || i < next);
  const calls = new Map<string, Part>();
  const results = new Map<string, Obj>();
  type Item = {
    turn: boolean;
    part?: Obj;
    skill?: Obj;
    loaded?: { path: string; rows: [number, string][]; via: string };
  };
  const order: Item[] = [];
  // the notes stored just before a user's message came with it: the files they give the agent are that turn's
  const ahead: (boolean | null)[] = new Array(evs.length).fill(null);
  let nxt: boolean | null = null;
  for (let i = evs.length - 1; i >= 0; i--) {
    if (i === start) nxt = true;
    else if (i === next) nxt = false;
    else if (evs[i].parts.some((p) => p.kind !== "note")) nxt = null;
    ahead[i] = nxt;
  }
  evs.forEach((e, i) => {
    const mine = want(i);
    for (const p of e.parts) {
      if (p.kind === "call") {
        const q = { ...(p as unknown as Obj), _at: e.at };
        order.push({ turn: mine, part: q });
        if (p.id) calls.set(p.id, q as unknown as Part);
      } else if (p.kind === "result" && p.id) {
        results.set(p.id, { ...(p as unknown as Obj), row_id: e.row });
      } else if (p.kind === "note") {
        const n = skillNote(p, calls);
        if (n) order.push({ turn: mine, skill: n });
        for (const [file, rows, how] of loadedOf(p))
          order.push({ turn: ahead[i] ?? mine, loaded: { path: file, rows, via: how } });
      }
    }
  });

  const change = (
    r: Rec | null,
    view: Obj | null,
    via: string,
    file: string,
    old: string | null,
    next: string,
    whole: boolean,
    error: boolean,
  ): void => {
    const k = knows(file);
    let f: File | null = null,
      src = -1;
    if (r) {
      f = r.file(file);
      src = r.source(f, via, whole ? "write" : "edit", view, error);
    }
    if (error) return;
    if (r && over) ask.needs?.add(file);
    if (whole) {
      const lines = next.split("\n");
      if (r && f) {
        f.created = f.created || k.rows.size === 0;
        Rec.block(f, src, {
          t: "write",
          lines: lines.slice(0, MAX_ROWS).map((l) => cut(l, LINE_CHARS)),
          cut: Math.max(0, lines.length - MAX_ROWS),
          created: k.rows.size === 0,
        });
      }
      const s = new Sheet();
      lines.forEach((t, i) => s.rows.set(i + 1, t));
      known.set(file, s);
      return;
    }
    const spot = place(k, old || "", next);
    if (spot === null) {
      if (r && f)
        Rec.block(f, src, {
          t: "diff",
          at: null,
          old: cut(old || "", COMMAND_OUTPUT).split("\n"),
          new: cut(next, COMMAND_OUTPUT).split("\n"),
        });
      return;
    }
    const [at, before, after] = spot;
    if (r && f) {
      const above: [number, string][] = [];
      for (let n = at - CONTEXT; n < at; n++) if (k.text(n) !== null) above.push([n, k.text(n)!]);
      const below: [number, string][] = [];
      for (let n = at + before.length; n < at + before.length + CONTEXT; n++)
        if (k.text(n) !== null) below.push([n + after.length - before.length, k.text(n)!]);
      Rec.block(f, src, { t: "diff", at, old: before, new: after, above, below });
    }
    k.replace(at, before, after);
  };

  /** Whether git made the change ag's hook found the call made (files.py's `by_git`): "ran", "meanwhile" or null. */
  const byGit = (part: Obj, t: Touch, says: (p: string) => boolean, ran: boolean): string | null => {
    const at = part._at as number | null | undefined;
    const near = (when: number | null, same: boolean) =>
      at !== null && at !== undefined && when !== null && Math.abs(at - when) <= (same ? SAME_ANSWER : GIT_WINDOW);
    const trees = t.reading.trees || [];
    let whose: string | null;
    if (ran || trees.some((w) => w[2])) whose = "ran";
    else if (
      t.named === 0 &&
      ((t.reading.changed || []).some(([when, same]) => near(when, same)) ||
        (t.how === "created" && trees.some((w) => !w[3] && near(w[1], false))))
    )
      whose = "meanwhile";
    else return null;
    return says(t.path!) ? null : whose;
  };

  const fromDisk = (
    r: Rec | null,
    view: Obj | null,
    via: string,
    part: Obj,
    own: CallFiles,
    result: Obj,
    rows: Touch[],
    error: boolean,
  ): void => {
    const writes = new Set(own.writes || []);
    const says = (p: string) => writes.has(p);
    const ran = !!own.git;
    for (const t of rows) {
      const file = t.path,
        how = t.how,
        d = t.detail;
      if (file === null || !how || !(how in TOUCH_KINDS)) continue;
      if (how === "read") {
        for (const [first, lines] of (d.lines as [number | null, string[]][]) || [])
          if (first !== null) lines.forEach((line, i) => knows(file).rows.set(first + i, line));
      } else if (how === "created" && !d.cut) {
        const s = new Sheet();
        ((d.lines as string[]) || []).forEach((line, i) => s.rows.set(i + 1, line));
        known.set(file, s);
      } else if (how === "modified" || how === "deleted") known.delete(file);
      const changing = CHANGING.has(how);
      if (changing && t.reading.ags && !says(file)) continue; // ag's own write
      if (!r) continue;
      const gits = changing ? byGit(part, t, says, ran) : null;
      const f = r.file(file);
      const src = r.source(f, via, TOUCH_KINDS[how], view, error, !!gits);
      const unnamed = changing && t.named === 0;
      r.checked(f, src, t.checked === null ? null : !!t.checked, !unnamed);
      if (gits === "meanwhile") Rec.block(f, src, { t: "note", text: "changed by git in another call while this ran" });
      else if (unnamed)
        Rec.block(f, src, { t: "note", text: "changed while this ran, though the call doesn't name it" });
      if (how === "read") {
        if (d.image && result.row_id !== null && result.row_id !== undefined)
          Rec.block(f, src, { t: "image", row_id: result.row_id, id: part.id ?? null });
        else if (d.unsplit) Rec.block(f, src, unsplit(viewOf(part).shape === SHAPE.SHELL, shownOf(result)));
        for (const [first, lines] of (d.lines as [number | null, string[]][]) || [])
          Rec.block(f, src, { t: "lines", start: first, lines });
      } else if (how === "hit") {
        if (d.listed) Rec.block(f, src, { t: "note", text: "listed by name" });
        if (d.hits && (d.hits as unknown[]).length) Rec.block(f, src, { t: "hits", rows: d.hits });
      } else if (how === "created") {
        f.created = f.created || !gits;
        Rec.block(f, src, { t: "write", lines: d.lines || [], cut: "cut" in d ? d.cut : 0, created: true });
      } else if (how === "modified") {
        const hunks = (d.hunks as Obj[]) || [];
        for (const h of hunks) {
          if (h.more) Rec.block(f, src, { t: "note", text: "more changes not shown" });
          else
            Rec.block(f, src, {
              t: "diff",
              at: h.at ?? null,
              old: h.old || [],
              new: h.new || [],
              above: h.above || [],
              below: h.below || [],
            });
        }
        if (!hunks.length)
          Rec.block(f, src, { t: "note", text: "changed at unknown lines. It wasn't seen before or isn't text." });
      } else Rec.block(f, src, { t: "note", text: "deleted" });
    }
  };

  const loaded = (r: Rec | null, l: NonNullable<Item["loaded"]>): void => {
    for (const [n, line] of l.rows) knows(l.path).rows.set(n, line);
    if (!r) return;
    r.current = null;
    const f = r.file(l.path);
    const src = r.source(f, l.via, "read", null, false);
    for (const [first, lines] of runs(l.rows)) Rec.block(f, src, { t: "lines", start: first, lines });
  };

  const skilled = (r: Rec | null, n: Obj): void => {
    if (!r) return;
    r.current = null;
    const last = r.commands.length ? r.commands[r.commands.length - 1] : null;
    const v = (((last || {}).call as Obj | undefined)?.view || {}) as Obj;
    const asked = v.shape === "skill" ? String(v.name || "") : "";
    const name = n.name as string;
    if (asked && (asked === name || asked.endsWith(`:${name}`)) && !last!.loaded) {
      Object.assign(last!, { output: cut(n.text as string, COMMAND_OUTPUT), loaded: true });
      return;
    }
    const args = n.args as string;
    r.commands.push({
      text: cut(`Load skill ${name}${args ? " " + args : ""}`, 200),
      error: false,
      running: false,
      call: { name: "skill", input: { skill: name, args }, view: { shape: "skill", title: "Skill", name, args } },
      output: cut(n.text as string, COMMAND_OUTPUT),
      files: [],
      loaded: true,
    });
  };

  let over = false; // (the call `apply` reads has its result)
  const apply = (r: Rec | null, part: Obj, own: CallFiles, result: Obj | null, found: ResultFiles): void => {
    over = result !== null;
    const name = String(part.name || ""),
      v = viewOf(part);
    const shape = v.shape;
    const error = !!(result && result.error);
    const text = String((result || {}).text || "");
    const shown = shownOf(result);
    const view = r ? callView(part as unknown as Part, undefined, 0) : null;
    if (r) {
      r.current =
        shape === "todo"
          ? null
          : {
              text: own.label ?? "",
              error,
              running: result === null,
              call: view,
              output: cut(String(result && "printed" in result ? result.printed : shown), COMMAND_OUTPUT),
              exit: (result || {}).exit ?? null,
              took: (result || {}).took ?? null,
              files: [],
            };
      if (r.current) r.commands.push(r.current);
    }
    const rows = part.id && result !== null ? touched.get(String(part.id)) : undefined;
    if (rows !== undefined) {
      const desc = typeof v.description === "string" ? v.description : "";
      const command = commandOf(part);
      const via = cut(strip(desc), 200) || (command ? cut(firstLine(command), 200) : name);
      fromDisk(r, view, via, part, own, result!, rows, error);
      return;
    }
    if (shape === SHAPE.READ && own.read) {
      const file = own.read;
      const got = error ? [] : found.lines || [];
      for (const [n, line] of got) knows(file).rows.set(n, line);
      if (r) {
        const f = r.file(file);
        const image = strip(text) === "[image]";
        const src = r.source(f, name, "read", view, error);
        if (image && result!.row_id !== null && result!.row_id !== undefined)
          Rec.block(f, src, { t: "image", row_id: result!.row_id, id: part.id ?? null });
        for (const [first, lines] of runs(got)) Rec.block(f, src, { t: "lines", start: first, lines });
      }
      return;
    }
    if (shape === SHAPE.WRITE || shape === SHAPE.EDIT || shape === SHAPE.PATCH) {
      for (const [file, old, next, whole] of own.edits || []) change(r, view, name, file, old, next, whole, error);
      return;
    }
    if (shape === SHAPE.SHELL) {
      const command = commandOf(part);
      const reads = (result === null ? own.shell?.reads : found.reads) || [];
      for (const [file, how, n, got] of reads) {
        if (how === "lines" && n !== null) (got as string[]).forEach((line, i) => knows(file).rows.set(n + i, line));
        else if (how === "hit" && !knows(file).rows.has(n as number)) knows(file).rows.set(n as number, got as string);
      }
      const desc = typeof v.description === "string" ? v.description : "";
      const via = desc || cut(firstLine(command), 200);
      for (const [file, how, what] of own.shell?.changes || []) {
        if (how === "write") change(r, view, via, file, null, what as string, true, error);
        else if (how === "pairs")
          for (const [old, next] of what as [string, string][]) change(r, view, via, file, old, next, false, error);
        else {
          if (r) {
            const f = r.file(file);
            const src = r.source(f, via, "edit", view, error);
            Rec.block(
              f,
              src,
              how === "append"
                ? { t: "append", lines: cut(what as string, COMMAND_OUTPUT).split("\n") }
                : { t: "note", text: `changed by ${what as string} at unknown lines` },
            );
          }
          if (how === "changed" && !error) known.delete(file);
        }
      }
      if (r) {
        const noted = new Set<string>();
        for (const [file, how, n, got] of reads) {
          const f = r.file(file);
          if (how === "hit")
            Rec.block(f, r.source(f, via, "hit", view, error), {
              t: "hits",
              rows: [[n, cut(got as string, LINE_CHARS)]],
            });
          else if (how === "maybe") {
            const src = r.source(f, via, "hit", view, error);
            if (!noted.has(file)) {
              noted.add(file);
              Rec.block(f, src, {
                t: "note",
                text: "searched together with other files, so its matches can't be told apart",
              });
            }
          } else {
            const src = r.source(f, via, "read", view, error);
            if (how === "lines") Rec.block(f, src, { t: "lines", start: n, lines: got });
            else Rec.block(f, src, unsplit(true, shown));
          }
        }
      }
      return;
    }
    if (shape === SHAPE.SEARCH && r) {
      const via = `${name} ${(v.pattern as string) || ""}`;
      for (const [file, n, line] of found.hits || []) {
        const f = r.file(file);
        if (n !== null) {
          const src = r.source(f, via, "hit", view, error);
          Rec.block(f, src, { t: "hits", rows: [[n, cut(line || "", LINE_CHARS)]] });
        } else Rec.block(f, r.source(f, via, "hit", view, error), { t: "note", text: "listed by name" });
      }
    }
  };

  for (const item of order) {
    const r = item.turn ? rec : null;
    if (item.part && r) r.atCall = (item.part._at as number | null) ?? null;
    else if (r) r.atCall = null;
    if (item.loaded) loaded(r, item.loaded);
    else if (item.skill) skilled(r, item.skill);
    else {
      const p = item.part!;
      const own = (p.files || {}) as CallFiles;
      const result = p.id ? (results.get(String(p.id)) ?? null) : null;
      const found = ((result && result.files) || {}) as ResultFiles;
      if (own.inner || (result && found.inner)) {
        // a script: the calls it makes, each with its own result -- a codex script's read from its call, a
        // galaxia_exec program's known only from its result (the platform's records of them: knowledge's programs.py)
        const inner = result && found.inner ? found.inner : own.inner!.map((q) => ({ ...q, result: null, found: {} }));
        for (const q of inner) {
          const call: Obj = { ...p, id: q.id, name: q.name, input: q.input, view: q.view || {}, action: q.action };
          delete call.calls;
          delete call.files;
          const res =
            q.result === null || q.result === undefined || !result
              ? null
              : (() => {
                  const out: Obj = {
                    ...result,
                    text: q.result!.text,
                    error: q.result!.error,
                    printed: q.result!.printed,
                  };
                  for (const k of ["shown", "exit", "took", "files", "spawned", "waited"]) delete out[k];
                  return out;
                })();
          apply(r, call, q.files || {}, res, (q as { found?: ResultFiles }).found || {});
        }
      } else apply(r, p, own, result, found);
    }
  }
  return made(rec);
}
