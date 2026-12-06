// What the Chat view shows of each turn, as the switches on top of the conversation have it (Tools.tsx): the agent's
// messages, its thinking, its commands -- and among those, each kind of command (cmdKind: by the view its harness gives
// the call) -- the messages to and from other agents (the coordinator's and other actors', a subagent's report, those
// it sent), and the notices of apps and watches. Each turned on or off by the reader, kept in this browser, the same for
// every actor. At first all but the commands: those off, the turn's latest call still shown under the rest while
// nothing readable followed it.
import { create } from "zustand";
import * as prefs from "../core/prefs";
import { envelopeOf } from "./Bubble";
import type { Command, Sender } from "./types";

export type Shown = "messages" | "thoughts" | "commands" | "agents" | "notices";

/** The switches, in the order the bar shows them: their words, and what each shows. */
export const SHOWN: readonly (readonly [Shown, string, string])[] = [
  ["messages", "Messages", "what the agent said"],
  ["thoughts", "Thoughts", "what the agent thought on the way"],
  ["commands", "Commands", "every command the agent ran, among its messages"],
  ["agents", "Other agents", "messages to and from other agents: the coordinator's, other actors', subagents' reports"],
  ["notices", "Notices", "what apps and watches told the agent: a background command ended, an actor it watches"],
];

export type CmdKind = "shell" | "read" | "edit" | "search" | "web" | "agent" | "skill" | "other";

/** The kinds of command, in the order the Commands list shows them, with their words. */
export const CMD_KINDS: readonly (readonly [CmdKind, string])[] = [
  ["shell", "Shell"],
  ["read", "Reads"],
  ["edit", "Edits"],
  ["search", "Searches"],
  ["web", "Web"],
  ["agent", "Subagents"],
  ["skill", "Skills"],
  ["other", "Other tools"],
];
const BY_KIND = new Set<string>(CMD_KINDS.map(([k]) => k));

/** A call's view's shape (the harness's rules': harnesses/base.py's Shape), by the kind of command it is. */
const BY_SHAPE: Record<string, CmdKind> = {
  shell: "shell",
  script: "shell",
  read: "read",
  edit: "edit",
  write: "edit",
  patch: "edit",
  search: "search",
  web: "web",
  agent: "agent",
  skill: "skill",
};

/** What kind of command a call is: by its view's shape; a skill the user loaded by its /name, a skill's. */
export function cmdKind(c: Pick<Command, "call" | "loaded">): CmdKind {
  if (c.loaded) return "skill";
  const shape = (c.call as { view?: { shape?: unknown } } | null)?.view?.shape;
  return (typeof shape === "string" && BY_SHAPE[shape]) || "other";
}

/** Which switch shows a message the agent was given, by who it is from -- as its bubble is drawn (Bubble.tsx's envelopeOf
 * and bubbleClass): a watch's news or an app's notice; any other sender's, a message between actors; null, the user's
 * own. */
export function senderShown(s: Sender | null | undefined): Shown | null {
  const env = envelopeOf(s);
  if (!env || (env.from === "app" && env.by_user === true)) return null; // ((1.11) an app carrying the user's words: theirs)
  return env.from === "update" || env.from === "app" ? "notices" : "agents";
}

const KEY = "ag-platform-chat-shown",
  KINDS_KEY = "ag-platform-chat-cmd-kinds-hidden";
const AT_FIRST: Record<Shown, boolean> = {
  messages: true,
  thoughts: true,
  commands: false,
  agents: true,
  notices: true,
};

function kept(): Record<Shown, boolean> {
  const got = prefs.json(KEY);
  const out = { ...AT_FIRST };
  if (got && typeof got === "object")
    for (const k of Object.keys(AT_FIRST) as Shown[]) {
      const v = (got as Record<string, unknown>)[k];
      if (typeof v === "boolean") out[k] = v;
    }
  return out;
}

export interface ShownState {
  on: Readonly<Record<Shown, boolean>>;
  /** the kinds of command left out while the commands show */
  hiddenCmds: ReadonlySet<CmdKind>;
  /** one switched on or off, and kept so */
  set: (k: Shown, on: boolean) => void;
  /** a kind of command shown or left out, and kept so */
  setCmd: (k: CmdKind, on: boolean) => void;
}

export const useShown = create<ShownState>()((set, get) => ({
  on: kept(),
  hiddenCmds: new Set(((prefs.list(KINDS_KEY) as string[] | null) || []).filter((k) => BY_KIND.has(k)) as CmdKind[]),
  set: (k, on) => {
    const now = { ...get().on, [k]: on };
    prefs.keep(KEY, now);
    set({ on: now });
  },
  setCmd: (k, on) => {
    const hiddenCmds = new Set(get().hiddenCmds);
    if (on) hiddenCmds.delete(k);
    else hiddenCmds.add(k);
    prefs.keep(KINDS_KEY, [...hiddenCmds]);
    set({ hiddenCmds });
  },
}));
