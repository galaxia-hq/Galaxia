// The kinds of an agent's events as Chat's backend reads them: the records (never the conversation), what the agent is
// told, and what its reads leave out or read apart.
import type { Part } from "./types.ts";

/** The records (galaxia/agents/log/data.py's RECORDS and APP_RECORDS; an app's own types are named `<app>.<what>`): never
 * the conversation. */
export const RECORDS = new Set([
  "model_call", "reply_part", "reply_end", "call_failed", "recap", "name", "harness", "session_file", "asked",
  "ask_settled", "turn_stopped", "task_started", "task_ended", "task_activity", "message_queued", "message_sent",
  "message_withdrawn", "file_touched", "chat_sent", "answer_given", "terminal_input", "actor_message", "role",
  "group", "folder", "filed", "session_made", "session_state", "session_discarded", "delivered",
  "app_opened", "app_closed", "app_attached", "app_detached", "app_call", "app_notified", "app_notice_settled",
  "app_named", "app_regrouped", "app_access", "app_machine", "chat_sending", "chat_stored", "started_by", "todos",
  "exec_call", "exec_ended",
]); // prettier-ignore
export const isRecord = (type: string): boolean => RECORDS.has(type) || type.includes(".");
/** What the agent is told, not what it says or is asked (data.py's TOLD): no call carrying an answer back. */
export const TOLD = new Set(["environment_update", "context_stream"]);
/** What the view reads none of: most of a long session's rows (the model calls, but after the conversation's newest). */
export const SKIP_FIRST = ["file_touched", "model_call", "task_activity"];
export const SKIP_FOLLOW = ["file_touched", "task_activity"];
export const REPLIES = ["reply_part", "reply_end", "model_call"];

/** An answer's piece, its end or a model call, kept after the conversation's newest event (data.py's `replies`). */
export interface Reply {
  row: number;
  type: string;
  at: number | null;
  answer: unknown;
  parts?: Part[];
  piece?: string;
  stop?: unknown;
  turn?: boolean;
}

/** The value at `path` in `x` (a Cut's path, in an event's part); undefined: nothing there. */
export function valueAt(x: unknown, path: (string | number)[]): unknown {
  let v = x;
  for (const k of path) {
    if (v === null || typeof v !== "object") return undefined;
    v = (v as Record<string | number, unknown>)[k];
  }
  return v;
}
