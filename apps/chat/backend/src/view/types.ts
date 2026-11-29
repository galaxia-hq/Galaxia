// What Chat's view is made of (DESIGN.md "Step 11b: the plan", phase 2): an agent's events as the system tier pages them
// (agents.events, agents.watch_events: AgentAPI's EventPage), what is the agent's own now beside them (agents.now:
// AgentAPI's AgentNow), and the view Chat draws (chat_view.py's, ported: view.ts).

/** A value of the events' JSON. */
export type Json = null | boolean | number | string | Json[] | { [k: string]: Json };
export type Obj = Record<string, unknown>;

/** A part of a conversation's event, as its harness's rules read it (data.py's `parts`), with what the agent layer's
 * reading of it says beside (events.py's `_read`): a call's `label` and `doing`, a result's `spawned`. */
export interface Part {
  kind: "text" | "thinking" | "call" | "result" | "note" | string;
  role?: string;
  text?: string;
  id?: string | null;
  name?: string;
  input?: unknown;
  action?: string | null;
  view?: Obj;
  calls?: Obj[];
  error?: boolean;
  shown?: string;
  exit?: unknown;
  took?: unknown;
  said?: { kind?: string; detail?: Obj };
  label?: string;
  doing?: string;
  spawned?: { id: string; name: string; later: boolean };
  loaded_by?: string; // (a skill's instructions: the call that loaded them, its `call_id` property)
}

/** Where a preview cut a body (events.py's `cut`): its path from the event, its whole size, what was kept. */
export interface Cut {
  path: (string | number)[];
  size: number;
  kept: number;
}

export interface Event {
  row: number;
  type: string;
  at: number | null;
  agent: string;
  text: string | null;
  payload: unknown;
  properties: Obj;
  parts: Part[];
  cut: Cut[];
  /** a record's, read with the session's directory: a file touch's (readings.py's touch_reading) */
  reading?: Obj;
}

export interface Withdrawn {
  row: number;
  read: number | null;
  at: number | null;
}

export interface Read {
  id: number;
  at: number | null;
  row: number | null;
}

export interface Page {
  events: Event[];
  first: number;
  next: number;
  more: boolean;
  newest: number;
  remade: boolean;
  withdrawn: Withdrawn[];
  reads: Read[];
  reads_next: number;
  reads_more: boolean;
}

/** What a page is asked for (agents.events' options). */
export interface PageAsk {
  after?: number;
  before?: number;
  types?: string[];
  skip?: string[];
  turns?: number;
  limit?: number;
  preview?: number;
  reads_after?: number;
  /** the session's directory: each call's reading of files too (its parts' `files`, a file touch's `reading`) */
  cwd?: string;
}

/** What is the agent's own now (agents.now: AgentAPI's AgentNow). */
export interface AgentNow {
  agent: string;
  group: string;
  status: string;
  code: string;
  turn_over: boolean;
  running: boolean;
  stopped: Obj | null;
  cut_off: string | null;
  cut: number | null;
  stop: Obj | null;
  failing: Obj | null;
  asking: Obj | null;
  background: Obj[];
  taken_back: Obj | null;
  queued: string[];
  sent: Obj[];
  ended: number;
  terminal: { open: boolean; shown: Obj | null; box: string | null; stopped_at: number | null; typed: number | null };
  harness?: string | null;
  esc_takes_back?: boolean;
  queue_ends_with_process?: boolean;
}

/** Where the events come from: the system tier's calls (production), or a test's or the differential's own. */
export interface Source {
  events(ask: PageAsk): Promise<Page>;
  body(row: number, path: (string | number)[]): Promise<unknown>;
}

/** harness_kit's Kind and Shape, as the parts carry them. */
export const Kind = {
  USER: "user",
  USER_COMMAND: "user_command",
  MID_TURN: "mid_turn",
  ASK_REPLY: "ask_reply",
  INTERRUPT: "interrupt",
  SKILL: "skill",
  AGENT_REPORT: "agent_report",
  PEER_MESSAGE: "peer_message",
  LOCAL_COMMAND: "local_command",
  COMMAND_OUTPUT: "command_output",
} as const;

export const Shape = {
  TODO: "todo",
  SKILL: "skill",
} as const;
