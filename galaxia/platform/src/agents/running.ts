// What runs, the agent's own (DESIGN.md, "Step 33": "What runs, the agent's own", 2026-12-08), beside exec.ts: what
// galaxia_running says of a program (`RunningProgram`: exec.ts's `running`), and a program's commands in flight as it
// ended, however it ended, stopped with it (`endCommands`): each its executor's `run` (not left in the background),
// found among its executor's `running` by its call's id (exec.ts's CALL_ID, `<run>:<n>`) and stopped with its `stop`,
// both called as the program's agent -- else why not said in its answer.
import type { ToolResult } from "../interfaces/apps.ts";
import type { Caller, ProgramTool } from "./exec.ts";

/** A program running now, as galaxia_running lists it (`Programs.running`): its run's id (galaxia_kill's), its
 * description (galaxia_exec's, the user's), how long it has run and may (seconds), the calls it made, its latest
 * (`last`: the tool, and what it was for), and whether a call of it is in flight now (`waiting`). */
export interface RunningProgram {
  id: string;
  description: string | null;
  seconds: number;
  timeout: number;
  calls: number;
  last: string | null;
  waiting: boolean;
}

/** How long a program's end waits for a command of its, in flight, to show among its executor's `running` (each of
 * FIND_TRIES reads FIND_WAIT ms apart): its `run` may not have reached the executor yet. */
const FIND_TRIES = 5;
const FIND_WAIT = 300;
const answer = (text: string, isError = false): ToolResult => ({ content: [{ type: "text", text }], isError });
const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

/** A call's result as an exec_call keeps it: its text, an image as "[image <type>]". */
export function resultText(result: ToolResult): string {
  return (result.content ?? [])
    .map((x) => {
      const p = (x && typeof x === "object" ? x : {}) as { type?: unknown; text?: unknown; mimeType?: unknown };
      return p.type === "text" ? String(p.text ?? "") : `[${String(p.type ?? "part")} ${String(p.mimeType ?? "")}]`;
    })
    .join("\n");
}

/** The commands of run `run` still in flight as it ended (`inFlight`: their calls' places -> what each runs),
 * stopped with it (module doc): each found among its executor's `running` by its call's id -- read again, FIND_TRIES
 * times, while some is not there yet and its call not over -- and stopped with its `stop`, both called as the agent
 * (`call`) -> what its answer says of each: stopped, or why not. One whose call ended meanwhile: nothing to say. */
export async function endCommands(
  run: string,
  inFlight: ReadonlyMap<number, string>,
  tools: readonly ProgramTool[],
  call: Caller,
): Promise<string[]> {
  if (inFlight.size === 0) return [];
  const said: string[] = [];
  const machine = (name: string) => tools.find((t) => t.kind === "machine" && t.tool === name);
  const [listing, stopping] = [machine("running"), machine("stop")];
  if (listing === undefined || stopping === undefined) {
    for (const what of inFlight.values()) said.push(`its command not stopped: ${what} -- its executor lists none`);
    return said;
  }
  const never = new AbortController().signal;
  const found = new Map<number, string>(); // its place -> the executor's id of its command
  let unread = "";
  for (let i = 0; i < FIND_TRIES && [...inFlight.keys()].some((n) => !found.has(n)); i++) {
    if (i) await sleep(FIND_WAIT);
    const got = await call(listing.name, {}, never).catch((err: unknown) => answer(String(err), true));
    if (got.isError) {
      unread = resultText(got);
      continue;
    }
    let listed: { id?: unknown; call?: unknown }[] = [];
    try {
      listed = ((JSON.parse(resultText(got)) as { commands?: unknown }).commands ?? []) as typeof listed;
    } catch {
      unread = "its executor's list was not JSON";
      continue;
    }
    unread = "";
    for (const c of Array.isArray(listed) ? listed : []) {
      const at =
        typeof c.call === "string" && c.call.startsWith(run + ":") ? Number(c.call.slice(run.length + 1)) : NaN;
      if (inFlight.has(at) && typeof c.id === "string") found.set(at, c.id);
    }
  }
  for (const [n, what] of inFlight) {
    const id = found.get(n);
    if (id === undefined) {
      if (inFlight.has(n)) said.push(`its command not stopped: ${what} -- ${unread || "not found running"}`);
      continue;
    }
    const got = await call(stopping.name, { id }, never).catch((err: unknown) => answer(String(err), true));
    said.push(
      got.isError ? `its command not stopped: ${what} -- ${resultText(got)}` : `its command stopped with it: ${what}`,
    );
  }
  return said;
}
