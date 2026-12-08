// The coordinator agents over the list's folders (application_layer/server/folders/coordinators.py, the design
// "Coordinator agents over folders"): which one is over which node of the tree (titles.ts's CoordinatorOver; none, its
// group's), starting one, and what the agent layer is told of each: its SCOPE (tree.ts's `scope`), set through
// AgentAPI (`set_scope`) -- after every change of the folders and groups (`follow`), and all of them at the
// platform's start (`followAtStart`), so they never drift.
//
//     nodeOf(row, overs)              a coordinator agent's node (tree.ts's)
//     byNode(rows)                    {node: its coordinator agent's session}: one a node, the first made
//     start(node, cwd, harness)       the coordinator agent over `node` ("all", "group:<name>" or a group's name,
//                                     "folder:<id>"), started (with no message yet) if it has none: in its group --
//                                     a folder's, the group the folder's "+" starts in (its group setting); one over
//                                     everything on its own, run under a group (AgentAPI's `start`, role
//                                     COORDINATOR, `alone`) -- then its node kept and its scope set
//     follow()                        every coordinator agent's scope worked out from the tree now, and those that
//                                     changed set (a repeat changes nothing; what the agent layer has asked of it
//                                     once, then kept as they are set); one whose node is gone (its folder deleted)
//                                     closed, once a platform's run -- it is over nothing now, and no message goes to it
//                                     -- but a lead (leads.ts: an actor made the coordinator agent of its subagents'
//                                     folder), which goes on with its own task, made ordinary again there
//     withOver(row)                   a session's row as the page reads it: its node beside it (`over`)
import { compare, sortedBy } from "../shared/order.ts";
import type { Agents, Row } from "./agent_calls.ts";
import { agentError, Refused } from "./errors.ts";
import { Lock } from "./lock.ts";
import type { CoordinatorOver, Titles } from "./titles.ts";
import type { Snapshot } from "./tree/nodes.ts";
import { aboveGroups, ALONE, groupNode, kind, nodeOf, sameScope, type Scope, Tree } from "./tree/walk.ts";

export const COORDINATOR = "coordinator";
export const START_TRIES = 60; // at the platform's start: tries to set every scope, while the agent side comes up
export const START_WAIT = 1.0; // seconds between them

export class Coordinators {
  private starting = new Lock();
  /** one `follow` at a time: the tree read and the scopes set from it together, so the last tree read is the one whose
   * scopes stay (a folder change's, a start's, the start of the platform's) -- never an older read's set after a
   * newer one's (`known` keeps it) */
  private following = new Lock();
  /** the coordinator agents closed for a node gone, by this platform's run */
  private closed = new Set<string>();
  /** {coordinator: its scope as the agent layer has it}: read once (AgentAPI's `scopes`), then kept as this platform
   * sets them -- it alone sets them */
  private known: Map<string, Scope> | null = null;

  /** (step 26) the leads (leads.ts): coordinator agents made so while they ran, over their subagents' folder -- one
   * whose folder is gone is not closed here, but made ordinary again by leads.ts */
  leads: () => ReadonlySet<string> = () => new Set();

  private agents: Agents;

  private read: () => Snapshot;

  private titles: Titles;

  private over: CoordinatorOver;

  /** the home's start group (the list's top's): what a folder with no group setting starts in */
  private startGroup: () => Promise<string>;

  constructor(
    agents: Agents,
    read: () => Snapshot,
    titles: Titles,
    over: CoordinatorOver,
    startGroup: () => Promise<string> = async () => "default",
  ) {
    this.agents = agents;
    this.read = read;
    this.titles = titles;
    this.over = over;
    this.startGroup = startGroup;
  }

  /** The list's tree, read now, with the groups' titles the reader gave. */
  async tree(): Promise<Tree> {
    return new Tree(this.read(), await this.agents.groupNames(), this.titles.stored(), false);
  }

  /** The coordinator agents among the sessions `rows`, the first made first. */
  static crews(rows: Row[]): Row[] {
    return sortedBy(
      rows.filter((r) => r.role === COORDINATOR),
      (r) => [String(r.created_at || "")],
    );
  }

  /** {node: its coordinator agent's session}, as the platform keeps them: one a node, the first made. */
  async byNode(rows?: Row[]): Promise<Map<string, Row>> {
    const got = rows ?? (await this.agents.sessions());
    const overs = this.over.overs();
    const out = new Map<string, Row>();
    for (const r of Coordinators.crews(got)) {
      const n = nodeOf(r, overs);
      if (!out.has(n)) out.set(n, r);
    }
    return out;
  }

  /** A session's row with the node its coordinator agent is over (null: its group's, or no coordinator agent). */
  withOver(row: Row, overs?: Record<string, string>): Row {
    const o = overs ?? this.over.overs();
    return { ...row, over: o[String(row.session_id || "")] ?? null };
  }

  /** The coordinator agent over `node` (module doc), started if it has none -> its session (`withOver`). Refused: an
   * actor on its own (no coordinator agent is over one), a node not there; or the agent layer's refusal. `started`, told
   * of one started now: whether its harness has a machine part (AgentAPI's Started `machine`). */
  async start(
    node: string,
    cwd: string | null = null,
    harness: string | null = null,
    started: { machine?: boolean } = {},
  ): Promise<Row> {
    let n = String(node || "").trim();
    if (n.startsWith(ALONE)) throw new Refused("an actor on its own has no coordinator agent");
    n = kind(n) ? n : groupNode(n);
    const t = await this.tree();
    if (t.path(n) === null) throw new Refused(`no folder ${n} in this home to put a coordinator agent over`);
    const above = aboveGroups(n);
    const agent = await this.starting.run(async () => {
      const rows = await this.agents.sessions();
      const row = (await this.byNode(rows)).get(n);
      if (row !== undefined)
        return { row: this.withOver(row) as Row | undefined, agent: undefined as string | undefined };
      let spec: { group: string; cwd: string; role: string; alone?: boolean; harness?: string };
      if (!above) {
        const folder = t.folderOf(n);
        const g = folder === null ? (t.groupOf(n) ?? "") : t.s.startGroup(folder, await this.startGroup());
        spec = g.startsWith(ALONE)
          ? { group: t.groups[0] ?? "", cwd: cwd ?? "", role: COORDINATOR, alone: true } // (a folder of on-its-own's)
          : { group: g, cwd: cwd ?? "", role: COORDINATOR };
      } else {
        const reads = t.reads(n);
        const latest = rows
          .filter((r) => reads.includes(String(r.gatherer)) && r.role !== COORDINATOR)
          .map((r, i) => ({ r, i }))
          .sort((a, b) => compare(String(b.r.created_at || ""), String(a.r.created_at || "")) || a.i - b.i)
          .map((x) => x.r); // (Python's sorted(reverse=True): equal keys kept in their order)
        const under = latest.length ? String(latest[0].gatherer) : (reads[0] ?? t.groups[0] ?? ""); // latest at work
        if (!under) throw new Refused("no group in this home to run a coordinator agent under");
        spec = { group: under, cwd: cwd ?? "", role: COORDINATOR, alone: true };
      }
      if (harness) spec.harness = harness; // (none named: the home's default)
      const made = await this.agents.start(spec);
      started.machine = !!made.machine;
      if (kind(n) !== "group") this.over.setOver([made.agent], n);
      await this.follow();
      return { row: undefined, agent: made.agent };
    });
    if (agent.row) return agent.row;
    return this.withOver(await this.agents.session(agent.agent as string));
  }

  /** Every coordinator agent's scope worked out from the tree now (tree.ts's `scope`), and set where it differs from
   * the agent layer's -> {agent: its scope}. One over a node no longer there is closed, once (module doc). One at a
   * time. */
  follow(): Promise<Record<string, Scope>> {
    return this.following.run(() => this.followNow());
  }

  private async followNow(): Promise<Record<string, Scope>> {
    const rows = await this.agents.sessions();
    const mine = Coordinators.crews(rows);
    if (!mine.length) return {};
    const overs = this.over.overs();
    const nodes: Record<string, string> = {};
    const member: Record<string, string> = {};
    for (const r of mine) {
      nodes[String(r.session_id)] = nodeOf(r, overs);
      member[String(r.session_id)] = String(r.gatherer || "");
    }
    const t = await this.tree();
    const have = await this.had();
    const out: Record<string, Scope> = {};
    for (const r of mine) {
      const c = String(r.session_id);
      const want = (out[c] = t.scope(nodes[c], nodes, member, c));
      if (!sameScope(have.get(c), want)) {
        try {
          await this.agents.setScope(c, want);
        } catch (err) {
          have.delete(c); // (not known now: asked again next time)
          throw err;
        }
        have.set(c, want);
      }
      if (t.path(nodes[c]) === null && !this.closed.has(c) && !this.leads().has(c)) {
        this.closed.add(c);
        try {
          if (r.pid || r.terminal) await this.agents.stop(c);
        } catch (err) {
          if (!agentError(err)) throw err;
        }
      }
    }
    return out;
  }

  /** The agent's scope as the agent layer has it no longer known (step 26: its role changed while it ran, its scope
   * set anew by the agent layer -- none, or dropped): asked again of it by the next `follow` that has one to set. */
  forget(agent: string): void {
    this.known?.delete(agent);
  }

  /** The scopes the agent layer has (`known`): asked of it the first time. */
  private async had(): Promise<Map<string, Scope>> {
    if (this.known === null) {
      const got = await this.agents.scopes();
      this.known = new Map(Object.entries(got ?? {}).sort((a, b) => compare(a[0], b[0])));
    }
    return this.known;
  }

  /** Every scope set as the platform starts (`follow`), tried again while the agent side comes up; in the background,
   * so the platform's start does not wait for it. */
  followAtStart(): void {
    void (async () => {
      let last: unknown = null;
      for (let i = 0; i < START_TRIES; i++) {
        try {
          await this.follow();
          return;
        } catch (err) {
          last = err; // tried again; said once it gives up
        }
        await new Promise((ok) => setTimeout(ok, START_WAIT * 1000).unref());
      }
      process.stderr.write(`platform: the coordinator agents' scopes not set: ${String((last as Error)?.message)}\n`);
    })();
  }
}
