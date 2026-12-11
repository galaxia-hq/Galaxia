import path from "node:path";
import type { AgentToolsParts } from "../interfaces/agents.ts";
import type { EventType } from "../interfaces/apps.ts";
import type { Recorder } from "./answered.ts";
import { EXEC, PROGRAMS_STREAM, RECORD_TYPES } from "./exec_names.ts";

/** The recorder for a tool call routed on behalf of one agent. */
export function programRecorder(
  { record, flushRecords }: Pick<AgentToolsParts, "record" | "flushRecords">,
  group: string,
  channel: string,
  chat: boolean,
): Recorder | undefined {
  if (!record || !flushRecords) return undefined;
  return { chat, record: (kind, payload) => record(group, channel, kind, payload), flush: flushRecords };
}

/** The host's writer as a program's records use it (apps/' `write` and `flush`), and its notes' follower (apps/'
 * `notes`: note_follow.ts's NoteFollows), which an answered program's end is told through. */
interface Writes {
  write(
    group: string,
    properties: Record<string, unknown>,
    events: Record<string, unknown>[],
    types: EventType[],
  ): void;
  flush(): Promise<void>;
  notes?: {
    woken(
      name: string,
      gatherer: string,
      channel: string,
      events: Record<string, unknown>[],
    ): Promise<Record<string, unknown>[]>;
  };
}

/** AgentToolsParts' `record` and `flushRecords` (main.ts's): a record written in its group, in the agent's channel,
 * behind and in order with the host's own writes, `at` the platform's clock -- and, given the platform's `home`
 * (2026-12-09), its `programsAt`: the answered programs running on kept in <home>/run/programs.json, the platform
 * named by its home (the restart sweep's, answered.ts's). */
export function programRecords(apps: Writes, now: () => number, home?: string) {
  return {
    ...(home !== undefined
      ? { programsAt: { registry: path.join(home, "run", "programs.json"), platform: home } }
      : {}),
    record: (group: string, channel: string, kind: string, payload: Record<string, unknown>) =>
      apps.write(
        group,
        { channel },
        [{ type: kind, payload: { ...payload, at: now() } }],
        RECORD_TYPES.filter((t) => t.name === kind),
      ),
    flushRecords: () => apps.flush(),
    /** An answered program's end told its agent (module doc): a context_stream of the galaxia app's in its channel --
     * the message that starts its next turn where its turn is over (NoteFollows' `woken`, as an executor's note is),
     * else a note its next model call carries. Never a user_message. */
    note: async (group: string, channel: string, text: string, said: Record<string, unknown>, wake = true) => {
      const events: Record<string, unknown>[] = [
        { type: "context_stream", payload: { stream: PROGRAMS_STREAM, author: EXEC, text, said, at: now() } },
      ];
      // (`wake` false: a note its next model call carries, never a turn of its own -- galaxia.notify's: NOTIFY)
      const left = wake && apps.notes ? await apps.notes.woken("galaxia", group, channel, events) : events;
      if (left.length) apps.write(group, { channel }, left, []);
    },
  };
}
