// How one part of an agent's events reads, as the turns show it (heads.ts's pass): a call's view, clipped
// (files.py's `_call_view`); a note of the harness's (files.py's `_note`: a skill loaded, a subagent's report, another
// session's message, a command and what it printed); and (step 30) who an app's note given as the agent worked is
// from. Apart from heads.ts, which reads a session's turns from them.
import { clip, pySlice } from "./text.ts";
import { Kind, type Obj, type Part } from "./types.ts";

/** The most of a command's output, and of a call's input or view, kept (files.py's). */
export const COMMAND_OUTPUT = 4000;

/** A call's view (its harness's rules'), or none. */
export const view = (p: Part | Obj): Obj => {
  const v = (p as Obj).view;
  return v && typeof v === "object" && !Array.isArray(v) ? (v as Obj) : {};
};

/** A call as its source shows it: its tool, its input and its view, clipped (files.py's `_call_view`). */
export function callView(p: Part, cuts: Record<string, number> | undefined, at: number): Obj {
  const sizes = new Map<string, number>();
  for (const [k, v] of Object.entries(cuts || {})) if (k.startsWith(`${at}/`)) sizes.set(k.slice(String(at).length), v);
  return {
    name: p.name ?? null,
    input: clip(p.input ?? null, COMMAND_OUTPUT, sizes, "/input"),
    view: clip(view(p), COMMAND_OUTPUT, sizes, "/view"),
  };
}

const NOTES: Record<string, string> = {
  [Kind.SKILL]: "skill",
  [Kind.AGENT_REPORT]: "report",
  [Kind.PEER_MESSAGE]: "peer",
  [Kind.LOCAL_COMMAND]: "command",
  [Kind.COMMAND_OUTPUT]: "printed",
};
const NEEDS: Record<string, string[]> = {
  skill: ["instructions"],
  report: ["text"],
  peer: ["text"],
  command: ["name"],
  printed: ["text"],
};

/** What a note of the harness's is, as the view shows it (files.py's `_note`); null for a note of another kind. */
export function note(part: Part, loadedBy: Obj | null): Obj | null {
  const read = (part.said || {}) as { kind?: string; detail?: Obj };
  const kind = NOTES[read.kind || ""];
  const said = (read.detail || {}) as Obj;
  if (kind === undefined || !NEEDS[kind].every((k) => k in said)) return null;
  const text = (k: string) => String((said[k] as string) || "");
  if (kind === "skill") {
    const given = loadedBy?.input;
    const inp = given && typeof given === "object" && !Array.isArray(given) ? (given as Obj) : {};
    return {
      kind,
      name: text("name") || String((inp.skill as string) || ""),
      args: text("args") || String((inp.args as string) || ""),
      text: text("instructions"),
    };
  }
  if (kind === "report") return { kind, from: text("from"), text: text("text") };
  if (kind === "peer") return { kind, name: text("name"), text: text("text") };
  if (kind === "command") return { kind, name: text("name") };
  return { kind, text: pySlice(text("text"), COMMAND_OUTPUT) };
}

/** (step 30) Who an app's note is from (a context_stream's payload, its part's text): its `sender` (the agent layer's,
 * an app's), else its `said` and the stream's label (an app's own events.insert); null: no app's message (another
 * stream's words, or none to read). */
export function appNoteSender(text: unknown): Obj | null {
  let payload: unknown;
  try {
    payload = typeof text === "string" ? JSON.parse(text) : null;
  } catch {
    return null;
  }
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) return null;
  const { sender, said, stream, text: words } = payload as Obj;
  if (sender && typeof sender === "object" && (sender as Obj).from === "app") return sender as Obj;
  if (!said || typeof said !== "object" || Array.isArray(said)) return null;
  const s = said as Obj;
  return {
    from: "app",
    id: null,
    name: typeof stream === "string" ? stream : null,
    kind: typeof s.kind === "string" ? s.kind : null,
    fields: s.fields && typeof s.fields === "object" ? s.fields : {},
    by_user: s.by_user === true,
    text: typeof words === "string" ? words : "",
  };
}
