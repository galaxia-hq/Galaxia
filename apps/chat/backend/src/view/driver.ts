// The comparison's Node side (tests/chat_backend.py drives it): Chat's backend's view made from pages a Python process
// reads from a database at each moment of a run, to be checked against chat_view.py's view of the same moment. One
// JSON message a line each way, over stdin and stdout:
//
//   in:   {id, op: "view", agent, at, now (AgentNow), from?, to?, mode}   the view, made by `mode`:
//           "follow"    the agent's view kept from the moment before, read on from its cursor, its earlier turns read
//           "first"     a first read alone (nothing kept): its earlier turns by their messages
//           "fresh"     a first read, its earlier turns read
//           "restart"   as "follow", what was kept written out and read back first (as Chat's data folder keeps it)
//         {id, op: "forget", agent}                                       nothing kept of it any more
//         {id, op: "turns", agent}                                        its kept carry's state: {carried, conv, bare}
//         {id, op: "steps", tail, step}                                   what is kept moved on by these (heads.ts)
//   out:  {ask, call: "events" | "body", args}   a page or a body, which the other side answers {answer, value | error}
//         {id, value} | {id, error}              a request's answer
import { createInterface } from "node:readline";
import { AgentView } from "./agent.ts";
import { steps } from "./heads.ts";
import type { AgentNow, Page, PageAsk, Source } from "./types.ts";

const views = new Map<string, AgentView>();
const waiting = new Map<number, { ok: (v: unknown) => void; fail: (e: Error) => void }>();
let asks = 0;

const send = (msg: unknown) => process.stdout.write(JSON.stringify(msg) + "\n");

function ask(call: string, args: unknown): Promise<unknown> {
  const k = ++asks;
  return new Promise((ok, fail) => {
    waiting.set(k, { ok, fail });
    send({ ask: k, call, args });
  });
}

const source: Source = {
  events: (a: PageAsk) => ask("events", a) as Promise<Page>,
  body: (row, path) => ask("body", { row, path }),
};

async function handle(m: Record<string, unknown>): Promise<unknown> {
  const agent = String(m.agent || "");
  if (m.op === "forget") {
    views.delete(agent);
    return null;
  }
  if (m.op === "steps") {
    steps(Number(m.tail), Number(m.step));
    return null;
  }
  if (m.op === "turns") {
    const v = views.get(agent);
    return v ? { carried: v.carry ? v.carry.heads.length : 0, conv: v.conv.length, bare: v.bare } : null;
  }
  const mode = String(m.mode || "follow");
  let v = mode === "first" || mode === "fresh" ? undefined : views.get(agent);
  if (v && mode === "restart") v = AgentView.fromJSON(JSON.parse(JSON.stringify(v.toJSON()))) || undefined;
  if (!v) v = new AgentView(agent);
  views.set(agent, v);
  await v.ready(source);
  if (mode !== "first") await v.fill(source);
  return v.viewOf(source, {
    now: (m.now as AgentNow) || null,
    at: Number(m.at),
    from: m.from as number,
    to: m.to as number,
  });
}

const lines = createInterface({ input: process.stdin });
lines.on("line", (line) => {
  if (!line.trim()) return;
  const m = JSON.parse(line) as Record<string, unknown>;
  if ("answer" in m) {
    const w = waiting.get(m.answer as number);
    waiting.delete(m.answer as number);
    if (w) {
      if ("error" in m) w.fail(new Error(String(m.error)));
      else w.ok(m.value);
    }
    return;
  }
  handle(m).then(
    (value) => send({ id: m.id, value }),
    (e: Error) => send({ id: m.id, error: `${e.message}\n${e.stack || ""}` }),
  );
});
lines.on("close", () => process.exit(0));
