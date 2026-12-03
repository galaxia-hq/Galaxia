// What the agent layer reads of a turn's calls beside their parts, as Chat's backend takes it (galaxia/agents/log/
// readings.py's call_reading, result_reading, touch_reading: their shapes here), and a file touch's record as the
// files pass reads it.
import type { Obj } from "./types.ts";

/** A call's reading of files (readings.py's call_reading). */
export interface CallFiles {
  label?: string;
  read?: string;
  edits?: [string, string | null, string, boolean][];
  search?: string;
  shell?: { here: string; changes: [string, string, unknown][]; reads: Found[] };
  git?: boolean;
  trees?: string[];
  writes?: string[];
  inner?: { id: string | null; name: string; input: unknown; view: Obj; action: unknown; files: CallFiles }[];
}
export type Found = [string, string, number | null, unknown];
/** A result's (readings.py's result_reading). */
export interface ResultFiles {
  lines?: [number, string][];
  reads?: Found[];
  hits?: [string, number | null, string | null][];
  inner?: {
    id: string | null;
    name: string;
    input: unknown;
    view: Obj;
    action: unknown;
    files: CallFiles;
    result: { text: string; error: boolean; printed: string } | null;
    found: ResultFiles;
  }[];
}
/** What ag's hook found a call did to a file (a file_touched record), with what git did then (its `reading`). */
export interface Touch {
  row: number;
  call: string;
  path: string | null;
  how: string | null;
  checked: number | null;
  named: number | null;
  detail: Obj;
  reading: { ags?: boolean; changed?: [number | null, boolean][]; trees?: [string, number | null, boolean, boolean][] };
}

const flag = (v: unknown): number | null => (v === null || v === undefined ? null : v ? 1 : 0);

/** A file_touched event's record as the pass reads it (files.py's `_touch_rows`): null for one of no call. */
export function touchOf(e: { row: number; payload: unknown; reading?: unknown }): Touch | null {
  const t = (e.payload && typeof e.payload === "object" ? e.payload : {}) as Obj;
  if (!t.call) return null;
  return {
    row: e.row,
    call: String(t.call),
    path: typeof t.path === "string" ? t.path : ((t.path ?? null) as string | null),
    how: (t.how ?? null) as string | null,
    checked: flag(t.checked),
    named: flag(t.named),
    detail: t.detail && typeof t.detail === "object" && !Array.isArray(t.detail) ? (t.detail as Obj) : {},
    reading: (e.reading && typeof e.reading === "object" ? e.reading : {}) as Touch["reading"],
  };
}
