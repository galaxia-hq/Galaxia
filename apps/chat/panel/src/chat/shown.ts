// What the Chat view shows of the agent's side of each turn, as the switches on top of the conversation have it
// (Tools.tsx): its messages (what it said, its harness's notes, the subagents it started), its thinking, its commands --
// each turned on or off by the reader, kept in this browser, the same for every actor. At first its messages and its
// thinking; its commands off, the turn's latest call still shown under the rest while nothing readable followed it.
import { create } from "zustand";
import * as prefs from "../core/prefs";

export type Shown = "messages" | "thoughts" | "commands";

/** The switches, in the order the bar shows them, with their words. */
export const SHOWN: readonly (readonly [Shown, string])[] = [
  ["messages", "Messages"],
  ["thoughts", "Thoughts"],
  ["commands", "Commands"],
];

const KEY = "ag-platform-chat-shown";
const AT_FIRST: Record<Shown, boolean> = { messages: true, thoughts: true, commands: false };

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
  /** one switched on or off, and kept so */
  set: (k: Shown, on: boolean) => void;
}

export const useShown = create<ShownState>()((set, get) => ({
  on: kept(),
  set: (k, on) => {
    const now = { ...get().on, [k]: on };
    prefs.keep(KEY, now);
    set({ on: now });
  },
}));
