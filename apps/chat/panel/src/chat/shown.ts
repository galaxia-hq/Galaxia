// What the Chat view shows of each turn, as the switches on top of the conversation have it (Tools.tsx): the agent's
// messages, its thinking, its commands -- and among those, each kind of command (cmdKind: by the view its harness gives
// the call) -- the messages to and from other agents (the coordinator's and other actors', a subagent's report, those
// it sent), and the notices of apps and watches. Each turned on or off by the reader, kept in this browser, the same for
// every actor. At first only the messages and the thoughts: the rest off, the turn's latest call still shown under the
// rest while nothing readable followed it.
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

// (kept under a key of its own since Other agents and Notices start off: those kept on before under the old key, back
// to off; the messages, thoughts and commands as the reader had them)
const KEY = "ag-platform-chat-shown-2",
  OLD_KEY = "ag-platform-chat-shown",
  KINDS_KEY = "ag-platform-chat-cmd-kinds-hidden";
const AT_FIRST: Record<Shown, boolean> = {
  messages: true,
  thoughts: true,
  commands: false,
  agents: false,
  notices: false,
};
const CARRIED: readonly Shown[] = ["messages", "thoughts", "commands"];

/** The switches as this browser keeps them; those it keeps none of, as at first. */
export function savedSwitches(): Record<Shown, boolean> {
  const now = prefs.json(KEY),
    got = now ?? prefs.json(OLD_KEY);
  const out = { ...AT_FIRST };
  if (got && typeof got === "object")
    for (const k of now ? (Object.keys(AT_FIRST) as Shown[]) : CARRIED) {
      const v = (got as Record<string, unknown>)[k];
      if (typeof v === "boolean") out[k] = v;
    }
  return out;
}

export interface ShownState {
  on: Readonly<Record<Shown, boolean>>;
  /** the kinds of command left out while the commands show: never every kind; none while the commands are off */
  hiddenCmds: ReadonlySet<CmdKind>;
  /** one switched on or off, and kept so -- Commands with its kinds: on, every kind; off, none */
  set: (k: Shown, on: boolean) => void;
  /** a kind of command shown or left out, and kept so -- the commands with it: one ticked while they are off, they on
   * with it alone; the last one unticked, they off */
  setCmd: (k: CmdKind, on: boolean) => void;
}

/** Commands and its kinds in step, as a box and the boxes under it are: the commands on while some kind shows, off
 * while none does -- off, no kind kept left out (ticked again, every kind shown). */
function inStep(on: Record<Shown, boolean>, hidden: Set<CmdKind>): Pick<ShownState, "on" | "hiddenCmds"> {
  const commands = on.commands && hidden.size < CMD_KINDS.length;
  return { on: { ...on, commands }, hiddenCmds: commands ? hidden : new Set() };
}

export const useShown = create<ShownState>()((set, get) => {
  const keep = (now: Pick<ShownState, "on" | "hiddenCmds">) => {
    prefs.keep(KEY, now.on);
    prefs.keep(KINDS_KEY, [...now.hiddenCmds]);
    set(now);
  };
  return {
    // (as this browser kept them -- in step, though kept apart before)
    ...inStep(
      savedSwitches(),
      new Set(((prefs.list(KINDS_KEY) as string[] | null) || []).filter((k) => BY_KIND.has(k)) as CmdKind[]),
    ),
    set: (k, on) => {
      const now = { ...get().on, [k]: on };
      if (k !== "commands") {
        prefs.keep(KEY, now);
        return set({ on: now });
      }
      keep(inStep(now, new Set()));
    },
    setCmd: (k, on) => {
      // while the commands are off, every kind left out: one ticked, it alone shown
      const hidden = new Set<CmdKind>(get().on.commands ? get().hiddenCmds : CMD_KINDS.map(([x]) => x));
      if (on) hidden.delete(k);
      else hidden.add(k);
      keep(inStep({ ...get().on, commands: true }, hidden));
    },
  };
});
