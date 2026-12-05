// agents.create on a machine picked (the Sidebar's "+" line, its machine drop-down): the new agent's own executor
// opened on that machine at its folder there, the executor placed on the machine first where it is not yet (as
// agents.executor does); where it can't be put there -- a folder that is no full path, the machine's own refusal, a
// harness with no machine part -- the start refused and the new agent, which never started, forgotten.
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { answers } from "../src/agents/starts.ts";
import type { AgentsParts } from "../src/interfaces/agents.ts";
import { AppError, type CallContext } from "../src/interfaces/dispatch.ts";

type Row = Record<string, unknown>;

/** What start() reads of agents/' parts: the agent layer (its start, session and discard, each call kept), the
 * executor opened for an agent, an app placed on a machine. */
function parts(machinePart: () => boolean) {
  const asked: [string, Row][] = [];
  const where: unknown[] = [];
  const placed: string[] = [];
  let onVm = false;
  const calls: Record<string, (a: Row) => unknown> = {
    start: () => ({ agent: "new1", v: 1, machine: machinePart() }),
    session: (a) => ({ session_id: a.agent, gatherer: "g", cwd: "/w/proj", harness: "claude" }),
    discard: () => null,
  };
  const p = {
    agents: {
      call: async (op: string, args: Row = {}) => {
        asked.push([op, args]);
        return calls[op](args);
      },
    },
    ownExecutor: async (_row: Row, at?: { machine?: string | null; folder?: string | null }) => {
      if (at?.machine === "vm" && !onVm) throw new AppError("Executor is not on machine vm yet", 409);
      where.push(at);
      return { id: "x1" };
    },
    place: async (app: string, m: string) => void (placed.push(`${app} on ${m}`), (onVm = true)),
    say: () => undefined,
  } as unknown as AgentsParts;
  return { p, asked, where, placed };
}

describe("agents.create on a machine picked", () => {
  it("opens its executor there, placed first; where it can't be, refused and the new agent forgotten", async () => {
    let machinePart = true;
    const { p, asked, where, placed } = parts(() => machinePart);
    const create = (a: Row) =>
      Promise.resolve(answers(p)["agents.create"]({} as CallContext, { group: "g", cwd: "/w/proj", ...a }));
    const forgotten = () => asked.filter(([op]) => op === "discard").map(([, a]) => a.agent);
    // this one ("local", as none): its own folder, or the one named
    await create({ machine: "local" });
    await create({ machine: "local", folder: "/w/other" });
    assert.deepEqual(where, [
      { machine: null, folder: null },
      { machine: null, folder: "/w/other" },
    ]);
    // another: placed there first, once; at the folder named, else its folder's last part under the home there
    await create({ machine: "vm", folder: "~/elsewhere" });
    await create({ machine: "vm" });
    assert.deepEqual(placed, ["executor on vm"]);
    assert.deepEqual(where.slice(2), [
      { machine: "vm", folder: "~/elsewhere" },
      { machine: "vm", folder: "~/proj" },
    ]);
    assert.deepEqual(forgotten(), []);
    // refused: a folder that is no full path (before any start); the machine's own refusal, a harness with no machine
    // part -- each new agent forgotten
    const starts = () => asked.filter(([op]) => op === "start").length;
    const before = starts();
    await assert.rejects(create({ machine: "vm", folder: "proj" }), { status: 400 });
    assert.equal(starts(), before);
    p.ownExecutor = async () => {
      throw new AppError("Executor: machine vm is unreachable since 2026-12-04T10:00:00.000Z", 503, "gone");
    };
    await assert.rejects(create({ machine: "vm" }), { status: 503, message: /unreachable/ });
    machinePart = false;
    await assert.rejects(create({ machine: "vm", harness: "antigravity" }), {
      status: 400,
      message: /this machine only/,
    });
    assert.deepEqual(forgotten(), ["new1", "new1"]);
  });
});
