// (37.3b) THE AGENTS' CALLS OF AN APP'S TOOLS WHILE THEY ARE ANSWERED (DESIGN.md "Step 37", 37.3b): what tools.ts's
// `callApp` keeps of each, by the id the call came with (1.14) -- whose it is and to which app (`forCall`: what the
// `coordinate` calls act for), and what the app did for it through those calls -- so that the app's backend going
// while it answers (its connection lost: "gone") never leaves the agent unsure what came of the call:
//
//     the app passed it on (actors.call_as)   the agent call's own answer, once it has one: what the tool answers
//     a tool that waits (its `waits`)         cut short, saying so: call it again to wait on (told.ts's `cutShort`)
//     the app did something else for it       not known whether it was done: check before doing it again
//     (grants.mint, grants.revoke)
//     nothing                                 not done: call it again (told.ts's `appRestarted`)
import type { Row } from "../interfaces/agents.ts";
import type { ToolResult } from "../interfaces/apps.ts";
import { AppError } from "../interfaces/dispatch.ts";
import { appRestarted, appUnknown, cutShort } from "./told.ts";

const text = (t: string): ToolResult => ({ content: [{ type: "text", text: t }], isError: false });
const failed = (t: string): ToolResult => ({ content: [{ type: "text", text: t }], isError: true });

interface Flight {
  row: Row;
  app: string;
  passed: Promise<ToolResult> | null;
  effects: number;
}

export class Flights {
  private flights = new Map<string, Flight>();

  /** The call `id` of a tool of `app`, by the agent of `row`, answered from now till `answered` settles: the app's
   * answer -- or, its backend gone meanwhile, what came of the call as the platform knows it (module doc). */
  async run(
    id: string,
    row: Row,
    app: string,
    tool: string,
    waits: boolean,
    answered: () => Promise<ToolResult>,
  ): Promise<ToolResult> {
    const f: Flight = { row, app, passed: null, effects: 0 };
    this.flights.set(id, f);
    try {
      return await answered();
    } catch (err) {
      if ((err as { kind?: unknown })?.kind !== "gone") throw err;
      if (f.passed !== null) return await f.passed;
      if (waits) return text(cutShort(tool));
      return failed(f.effects ? appUnknown(tool) : appRestarted(tool));
    } finally {
      this.flights.delete(id);
    }
  }

  /** The row of the agent whose call of a tool of app `app`, with the id `id`, is being answered now -- what the
   * `coordinate` calls act for: never an agent the app names, nor one whose call is over. AppError (403) else. */
  forCall(id: string, app: string): Row {
    return this.flight(id, app).row;
  }

  /** What the app did for the call `id` through the `coordinate` calls: passed it on (its answer), or something else. */
  began(id: string, app: string, what: { passed?: Promise<ToolResult>; effect?: boolean }): void {
    const f = this.flight(id, app);
    if (what.passed) {
      f.passed = what.passed;
      void what.passed.catch(() => undefined);
    }
    if (what.effect) f.effects += 1;
  }

  private flight(id: string, app: string): Flight {
    const got = id ? this.flights.get(id) : undefined;
    if (got === undefined || got.app !== app)
      throw new AppError(
        `${id || "(no call)"}: no call of a tool of ${app}'s is being answered with that id -- what it asks for an ` +
          "agent, it asks while it answers that agent's call, by the id the call came with",
        403,
      );
    return got;
  }
}
